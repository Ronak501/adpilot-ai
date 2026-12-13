"""Verify and package the local solution. Never uploads anything."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import csv, json, shutil, subprocess, sys, uuid, hashlib

CODE=Path(__file__).resolve().parent
ROOT=CODE.parent

def csv_rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.reader(f))

def verify():
    csv_path=ROOT/'output.csv'
    header,*plans=csv_rows(csv_path)
    assert header==csv_rows(ROOT/'dataset/output.csv')[0]
    questions=csv_rows(ROOT/'dataset/marketing_requests.csv')[1:]
    traces=[json.loads(line) for line in (CODE/'evaluation/traces.jsonl').read_text(encoding='utf8').splitlines()]
    assert len(questions)==len(plans)==len(traces)==len(set(p[0] for p in plans))==500
    report=(CODE/'evaluation/evaluation.md').read_text(encoding='utf8')
    for q,row,t in zip(questions,plans,traces):
        assert len(row)==8 and q[0]==row[0]==t['q']['case_id']
        assert report.count('- '+q[0]+' | ')==1
        from audit import audit
        assert all(t['checks'].values()) and not audit(t)[0],q[0]
        for name,value in zip(header,row):
            if name.endswith('_json'):
                arr=json.loads(value)
                assert isinstance(arr,list) and all(isinstance(x,dict) for x in arr)
                assert arr==t['plan'][name]
        assert row[-1]==t['plan']['rationale']
        assert float(row[2])==t['plan']['unallocated_budget_usd']>=0
        assert abs(sum(a['allocation_usd'] for a in json.loads(row[1]))+float(row[2])-float(q[5]))<.005
    assert csv_path.stat().st_size<=52428800
    return any('gemini' in t for t in traces)

def package():
    if not __debug__: raise RuntimeError('Assertions must be enabled')
    live=verify()
    folder=ROOT/'.adpilot'/uuid.uuid4().hex
    folder.mkdir(parents=True)
    try:
        target=folder/'code.zip'
        files=list(CODE.glob('*.py'))+[CODE/f for f in ('requirements.txt','README.md','evaluation/evaluation.md','evaluation/usage_report.md','evaluation/traces.jsonl','evaluation/benchmark.md','evaluation/audit.csv','web/index.html','web/app.js','web/style.css')]
        with ZipFile(target,'w',ZIP_DEFLATED) as z:
            for path in files:
                assert not path.is_symlink()
                z.write(path,path.relative_to(CODE).as_posix())
        with ZipFile(target) as z:
            assert z.testzip() is None and target.stat().st_size<=52428800
            z.extractall(folder/'code')
        if not live:
            shutil.copytree(ROOT/'dataset',folder/'dataset')
            subprocess.run([sys.executable,'code/main.py'],cwd=folder,check=True)
            assert (ROOT/'output.csv').read_bytes()==(folder/'output.csv').read_bytes()
            print('Fresh extraction reproduced the CSV byte for byte.')
        else:
            print('Gemini run: re-generation skipped to avoid new charges.')
        dest=ROOT/'code.zip'
        if dest.exists():
            dest.replace(ROOT/'.adpilot'/('previous-'+uuid.uuid4().hex+'.zip'))
        target.replace(dest)
        for f in (dest,ROOT/'output.csv'):
            print(f.name,f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())
    finally:
        if folder.parent==ROOT/'.adpilot' and len(folder.name)==32:
            shutil.rmtree(folder)

if __name__=='__main__': package()
