"""Portable source-backed example report for v2 quality validation."""
import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.benchmark_sources import write_json
from scripts.render_benchmark_report import pack_bytes_as_text
from scripts.quality_validation import read


def render(directory,source_path,review_name='review'):
    review=read(directory/review_name/'semantic-review.json');source=read(source_path)
    cases=[{k:c[k] for k in ['id','question','references','metric','original_context_tokens','variants']} for c in source['cases']]
    for c in cases:
        for v in c['variants']:
            for name in ['after_html','after_text','prompt_sha256']:v.pop(name,None)
            v['calls']=[{k:r[k] for k in ['repeat','score','answer']} for r in v['calls']]
    data={'validation':review,'cases':cases,'usage':read(directory/review_name/'review-usage.json')}
    encoded=gzip.compress(json.dumps(data,ensure_ascii=False).encode('utf-8'),compresslevel=9,mtime=0)
    template=(ROOT/'scripts/quality_validation_report.html').read_text(encoding='utf-8')
    (directory/'report.html').write_text(template.replace('__DATA__',pack_bytes_as_text(encoded)).replace('__BYTES__',str(len(encoded))).replace('__REVIEW_PATH__',review_name),encoding='utf-8')


def package(directory):
    secret=Path('C:/Users/troym/Git/PromptCompression/compress-usagetap-key.local.txt').read_bytes().strip()
    patterns=[re.compile(rb'sk-(?:proj-)?[A-Za-z0-9_-]{20,}'),re.compile(rb'Bearer\s+[A-Za-z0-9_.-]{20,}')]
    for name in ['quality_validation.py','semantic_review.py','render_quality_validation.py','quality_validation_report.html','render_benchmark_report.py','benchmark_report.html','codex_benchmark.py','benchmark_sources.py','benchmark_scoring.py','benchmark_costs.py']:
        dest=directory/'reproducibility/scripts'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'scripts'/name,dest)
    for name in ['benchmark_pricing_terra.json','benchmark_pricing_sol.json']:
        dest=directory/'reproducibility/data'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'data'/name,dest)
    for name in ['test_quality_validation.py','test_semantic_review.py']:
        dest=directory/'reproducibility/tests'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/'tests'/name,dest)
    def scan(data):
        if secret in data or any(p.search(data) for p in patterns):raise ValueError('Credential scan failed')
    files=[p for p in directory.rglob('*') if p.is_file() and p.name not in ['checksums.json','archive-validation.json','all-results.zip']]
    checksums={str(p.relative_to(directory)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    for p in files:scan(p.read_bytes())
    write_json(directory/'checksums.json',checksums)
    archive=directory/'all-results.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in [*files,directory/'checksums.json']:z.write(p,str(p.relative_to(directory)).replace('\\','/'))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for n in z.namelist():
            data=z.read(n);scan(data)
            if n!='checksums.json':assert hashlib.sha256(data).hexdigest()==checksums[n]
    write_json(directory/'archive-validation.json',{'members':len(files)+1,'credential_scan':'passed: exact private key plus credential patterns in exports and decompressed archive members','archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'member_checksums':'verified'})
    print(f'Packaged {len(files)+1} scanned members: {archive}')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--directory',type=Path,required=True);p.add_argument('--source',type=Path);p.add_argument('--review-name',default='review');p.add_argument('--package',action='store_true');args=p.parse_args()
    if args.package:package(args.directory)
    else:render(args.directory,args.source,args.review_name)
