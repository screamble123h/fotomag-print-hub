"""Build only the approved customer-facing static release.
Read-only check by default. --output must be a new directory outside the checkout.
No network, deployment, server changes, customer data, or secrets.
"""
from pathlib import Path
import argparse,hashlib,json,os,re,subprocess,sys
from lan_release import ROOT_FILES,relative_name,check_limits,SECRET,lan_index
from release_assets import update
from consent_revision import check_consent
ROOT=Path(__file__).resolve().parents[1]
ALLOW=ROOT/'scripts/public_release_files.txt'
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args])
def sha(data):return hashlib.sha256(data).hexdigest()
def inventory():
    names=ALLOW.read_text(encoding='utf-8').splitlines()
    assert names==sorted(set(names)) and '.nojekyll' in names
    assert ROOT_FILES.issubset(names)
    tracked=sorted(x.decode('utf-8') for x in git('ls-files','-z','--',*sorted(ROOT_FILES),'assets','.nojekyll').split(b'\0') if x)
    assert names==tracked,'Static inventory changed; review exact additions before release'
    for name in names:
        p=ROOT/name
        if name!='.nojekyll':relative_name(name)
        assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(ROOT.resolve())
        assert not getattr(p.lstat(),'st_file_attributes',0)&0x400
        assert not re.search(r'(^|/)(preview|tests?|fixtures?|private|docs|scripts|android-wifi)(/|$)',name,re.I)
        if p.suffix.lower() in {'.html','.js','.css','.json','.svg','.txt','.webmanifest'}:
            assert not SECRET.search(p.read_bytes()),'Potential secret in '+name
    check_limits(ROOT,[n for n in names if n!='.nojekyll'])
    assert not update(ROOT),'Stale content versions'
    check_consent(ROOT)
    assert (ROOT/'.nojekyll').stat().st_size==0
    for name in ('assets/smart-order/index.html','assets/smart-order/receive.html'):
        assert name in names
    print('PASS exact static allowlist:',len(names),'public files;',len(names)-1,'LAN files; no preview, tests, archives or source folders')
    return names
def build(output,names):
    assert not output.exists() and not output.resolve().is_relative_to(ROOT.resolve())
    assert output.is_absolute()
    assert not git('status','--porcelain'),'Commit and review before building release'
    commit=git('rev-parse','HEAD').decode().strip()
    output.mkdir()
    result={'schema':1,'source_commit':commit,'public':{},'lan':{}}
    for flavor in ('public','lan'):
        folder=output/flavor;folder.mkdir()
        for name in names:
            if flavor=='lan' and name=='.nojekyll':continue
            raw=(ROOT/name).read_bytes()
            if flavor=='lan' and name=='index.html':raw=lan_index(raw)
            p=folder/name;p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb') as f:f.write(raw)
            assert sha(p.read_bytes())==sha(raw)
            result[flavor][name]={'bytes':len(raw),'sha256':sha(raw)}
        assert not update(folder,include_worker=flavor=='public')
        check_consent(folder)
        actual=sorted(x.relative_to(folder).as_posix() for x in folder.rglob('*') if x.is_file())
        assert actual==sorted(result[flavor])
    (output/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('BUILT',commit,'public/LAN manifest SHA256',sha((output/'manifest.json').read_bytes()))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path);args=parser.parse_args()
    names=inventory()
    if args.output:build(args.output,names)
