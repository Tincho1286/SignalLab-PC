"""Generate Windows resource metadata without loading desktop or scientific engines."""
from pathlib import Path
import argparse,ast,json,re,sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from signallab_pc.update_manifest import FINAL_RANK, native_file_version, version_order

def version_metadata(filename=None):
    tree=ast.parse((ROOT/'signallab_pc/__init__.py').read_text(encoding='utf-8'))
    value=next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='__version__' for target in node.targets))
    numeric=native_file_version(value)
    flags='0x2' if version_order(value)[3] < FINAL_RANK else '0x0'
    if filename is None:filename='SignalLab-PC-'+value+'.exe'
    if not re.fullmatch(r'SignalLab-PC-[A-Za-z0-9._-]+\.exe',filename):raise ValueError('Unexpected portable filename.')
    fields={'CompanyName':'SignalLab PC contributors','FileDescription':'SignalLab PC - Signals and Systems Laboratory','FileVersion':'.'.join(map(str,numeric)),'InternalName':'SignalLab PC','LegalCopyright':'Copyright (C) 2026 SignalLab PC contributors','OriginalFilename':filename,'ProductName':'SignalLab PC','ProductVersion':value}
    strings=',\n'.join('StringStruct('+repr(key)+', '+repr(text)+')' for key,text in fields.items())
    resource='VSVersionInfo(ffi=FixedFileInfo(filevers='+repr(numeric)+', prodvers='+repr(numeric)+', mask=0x3f, flags='+flags+', OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)), kids=[StringFileInfo([StringTable("040904B0", ['+strings+'])]), VarFileInfo([VarStruct("Translation", [1033,1200])])])\n'
    return resource,{'version':value,'file_version':fields['FileVersion'],'filename':filename,'product_name':fields['ProductName']}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--filename');parser.add_argument('--output',type=Path,required=True);parser.add_argument('--metadata-output',type=Path,required=True)
    args=parser.parse_args();resource,details=version_metadata(args.filename)
    for path,text in ((args.output,resource),(args.metadata_output,json.dumps(details,indent=2)+'\n')):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf-8',newline='\n')

if __name__=='__main__':main()
