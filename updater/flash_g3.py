"""Application-only updater for matching stock G3 ESP32-S3/16 MB MCUs."""
import argparse,datetime,hashlib,json,os,re,struct,subprocess,time,zlib
from pathlib import Path
import esptool.cmds as cmds
import serial
from binary_validation import image_header,partition_entries

BASE=Path(__file__).resolve().parent
IMAGE=BASE/'firmware-station-g2-2.8.3.65961e2-22dbm.bin'
SHA='225381f7d1fd94e8eb4254b0045fc2dbda265401a9af66bd7c04080997133762'
APP=0x10000
FLASH=0x1000000

def confirm_apply(read_input=input):
    while True:
        answer=read_input('Type FLASH (any letter case), then press Enter to apply; Enter alone cancels: ').strip()
        if not answer:return False
        if answer.casefold()=='flash':return True
        print('Unrecognized response. Type FLASH to apply, or press Enter alone to cancel.',flush=True)

def validate_image(data):
    if hashlib.sha256(data).hexdigest()!=SHA:raise RuntimeError('Firmware checksum differs from the verified build')
    header=image_header(data)
    if header['chip_id']!=9 or not header.get('checksum_valid') or not header.get('appended_digest_valid') or header['trailing_bytes']:
        raise RuntimeError('Invalid ESP32-S3 application image')
    return header

def validate_layout(prefix,length):
    entries=partition_entries(prefix[0x8000:0x8C00])
    apps=sorted((p for p in entries if p['type']==0 and 0x10<=p['subtype']<0x20),key=lambda p:p['subtype'])
    if [p['subtype'] for p in apps]!=list(range(0x10,0x10+len(apps))):
        raise RuntimeError('Unsupported OTA partition numbering; nothing written')
    app=next((p for p in apps if p['subtype']==0x10),None)
    if not app or int(app['offset'],16)!=APP or length>app['size_bytes'] or app['flags']:
        raise RuntimeError('Unsupported application partition; nothing written')
    if any(int(p['offset'],16)+p['size_bytes']>FLASH for p in entries):raise RuntimeError('Partition extends beyond flash')
    ota=next((p for p in entries if p['type']==1 and p['subtype']==0),None)
    if not ota:raise RuntimeError('No known OTA selection metadata')
    base=int(ota['offset'],16);seq=[];records=[]
    for delta in (0,0x1000):
        record=prefix[base+delta:base+delta+32]
        if len(record)!=32:raise RuntimeError('OTA metadata outside supported prefix')
        records.append(record)
        number=struct.unpack_from('<I',record)[0];state,crc=struct.unpack_from('<II',record,24)
        if 0<number<0xffffffff and state not in (3,4) and zlib.crc32(record[:4],0xffffffff)==crc:seq.append(number)
    # The stock ESP-IDF loader selects OTA0 for blank metadata without a factory app.
    initial=all(record==b'\xff'*32 for record in records) and not any(p['type']==0 and p['subtype']==0 for p in entries)
    if not (initial or seq and int(apps[(max(seq)-1)%len(apps)]['offset'],16)==APP):
        raise RuntimeError('Board is not booting the expected app0; nothing written')
    return app['size_bytes']

def image_length(read,capacity):
    head=read(APP,24)
    if len(head)!=24 or head[0]!=0xE9 or not 1<=head[1]<=16 or struct.unpack_from('<H',head,12)[0]!=9:
        raise RuntimeError('No supported existing ESP32-S3 application')
    cursor=24
    for _ in range(head[1]):
        if cursor+8>capacity:raise RuntimeError('Existing app header exceeds partition')
        _,length=struct.unpack('<II',read(APP+cursor,8));cursor+=8+length
        if cursor>capacity:raise RuntimeError('Existing app segment exceeds partition')
    end=cursor+15-cursor%16+1+(32 if head[23]==1 else 0)
    if end>capacity:raise RuntimeError('Existing application exceeds partition')
    return end

def validate_original(data):
    header=image_header(data)
    if header['chip_id']!=9 or not header.get('checksum_valid') or not header.get('appended_digest_valid') or header['trailing_bytes']:
        raise RuntimeError('Existing application integrity failed; nothing written')
    if b'station-g2\x00' not in data:raise RuntimeError('Installed target is not station-g2; this updater cannot program this board')
    return header.get('app_descriptor',{})

def private_run(mac):
    root=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData'/'Local')))/'G3FirmwareBackups'
    root.mkdir(parents=True,exist_ok=True)
    account=subprocess.check_output(['whoami'],text=True).strip()
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder=root/(stamp+'-'+mac.replace(':',''));folder.mkdir(exist_ok=False)
    subprocess.run(['icacls',str(folder),'/inheritance:r','/grant:r',account+':(OI)(CI)F','SYSTEM:(OI)(CI)F'],check=True,stdout=subprocess.DEVNULL)
    return folder

def capture(esp,port,path):
    data=bytearray();esp._port.timeout=.25;esp.hard_reset();deadline=time.monotonic()+45;reopened=False
    with path.open('wb') as log:
        while time.monotonic()<deadline:
            try:chunk=esp._port.read(esp._port.in_waiting or 1)
            except (serial.SerialException,OSError):
                if reopened:raise
                esp._port.close();time.sleep(1)
                stream=serial.Serial(port=None,baudrate=115200,timeout=.25);stream.dtr=False;stream.rts=False
                stream.port=port;stream.open();esp._port=stream;reopened=True;continue
            if chunk:data.extend(chunk);log.write(chunk);log.flush()
    text=data.decode('utf-8',errors='replace')
    evidence=[re.sub(r'\x1b\[[0-9;]*m','',line) for line in text.splitlines() if any(s in line for s in
        ('Final Tx power:','SX126x init result','Power output set to','Frequency set to','Obtained IP address:'))]
    for line in evidence:print(line,flush=True)
    init=[int(x) for x in re.findall(r'SX126x init result\s+(-?\d+)',text)]
    resets=len(re.findall(r'rst:0x[0-9a-fA-F]+',text))
    migration='Restarting after NimBLE bond cleanup' in text
    faults=any(s in text for s in ('Guru Meditation',"panic'ed",'abort() was called','Brownout detector was triggered',
        'WDT_SYS_RESET','WDT_CPU_RESET','SX126x re-init failed','SX126x unrecoverable'))
    faults |= any(x!=0 for x in init)
    faults |= resets>(2 if migration else 1)
    faults |= bool(re.search(r'SX126X set(?:Frequency|Bandwidth|SpreadingFactor|CodingRate|SyncWord|CurrentLimit|PreambleLength|OutputPower)',text))
    return dict(radio_initialized=bool(init) and all(x==0 for x in init),boot_fault_observed=faults,
        initial_bluetooth_bond_migration=migration,reset_markers=resets,evidence=evidence)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',required=True)
    parser.add_argument('--apply',action='store_true');parser.add_argument('--full-backup',action='store_true')
    args=parser.parse_args()
    if not args.apply:raise SystemExit('No device accessed. Use --apply to run the interactive updater.')
    data=IMAGE.read_bytes();validate_image(data)
    esp=None;folder=None;result={'flash_verified':False,'application_only':True,'configuration_migration':False,'image_sha256':SHA}
    try:
        esp=cmds.detect_chip(port=args.port,baud=115200)
        if esp.CHIP_NAME!='ESP32-S3':raise RuntimeError('This updater requires an ESP32-S3')
        if not any('PSRAM 8MB' in s for s in esp.get_chip_features()):raise RuntimeError('Matching stock MCU with 8 MB PSRAM required')
        mac=':'.join(f'{n:02x}' for n in esp.read_mac());cmds.attach_flash(esp)
        if (esp.flash_id()>>16)&255!=0x18:raise RuntimeError('Exactly 16 MB flash required')
        print(f'Identified {args.port}: ESP32-S3, 16 MB flash, MAC {mac}.',flush=True)
        print('Checking the existing target and saving its application before any firmware write.',flush=True)
        folder=private_run(mac);result.update(port=args.port,mac=mac,private_backup_directory=str(folder))
        def read(address,size):return cmds.read_flash(esp,address,size,flash_size='16MB',no_progress=True)
        prefix=read(0,0x10000);(folder/'original-prefix.bin').write_bytes(prefix)
        capacity=validate_layout(prefix,len(data));old_length=image_length(read,capacity)
        span=(len(data)+4095)&~4095;read_length=max(span,old_length)
        print('Saving existing application for rollback (usually about 2–3 minutes).',flush=True)
        original=read(APP,read_length);descriptor=validate_original(original[:old_length])
        (folder/'original-application-and-write-span.bin').write_bytes(original)
        result.update(original_application_descriptor=descriptor,original_application_bytes=old_length,
            original_application_backup_sha256=hashlib.sha256(original).hexdigest(),write_span_bytes=span)
        if args.full_backup:
            print('Full 16 MB backup selected; allow about 18 minutes.',flush=True)
            entire=read(0,FLASH)
            if len(entire)!=FLASH:raise RuntimeError('Full backup length failed')
            (folder/'full-flash.bin').write_bytes(entire);result['full_backup_sha256']=hashlib.sha256(entire).hexdigest()
        (folder/'backup-manifest.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(f"Ready: {mac}, stock station-g2, application descriptor {descriptor.get('version')}.",flush=True)
        print('Private backup:',folder)
        print('This writes only the new application at 0x10000; it imports no node settings.')
        if not confirm_apply():
            result['cancelled']=True;print('Cancelled; nothing written.',flush=True);return
        esp=cmds.run_stub(esp);esp.WRITE_FLASH_ATTEMPTS=1
        cmds.write_flash(esp,[(APP,data)],flash_mode='keep',flash_freq='keep',flash_size='16MB',
            compress=True,no_progress=True,erase_all=False,force=False)
        cmds.verify_flash(esp,[(APP,data)],flash_size='16MB',diff=False);result['flash_verified']=True
        print('Device digest matches. Capturing startup for 45 seconds.',flush=True)
        result.update(capture(esp,args.port,folder/'startup.log'))
        result['complete']=result['radio_initialized'] and not result['boot_fault_observed']
        print('Firmware cap is 22 dBm. The actual drive follows this node\'s configured TX setting, up to 22 dBm.')
        print('Private backup:',folder)
        if not result['complete']:raise RuntimeError('Firmware written, but boot/radio verification is incomplete; inspect private startup.log')
        print('UPDATE COMPLETE. Configure this node normally in the Meshtastic app.',flush=True)
    finally:
        if esp is not None:
            if not result.get('flash_verified'):
                try:esp.hard_reset()
                except Exception:pass
            esp._port.close()
        if folder is not None:(folder/'update-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')

if __name__=='__main__':main()
