"""Reuse the frozen step78 vLLM/Harbor runner; default prepares CPU-only plans."""
import argparse,datetime as dt,hashlib,importlib.util,json,os,subprocess,sys
from pathlib import Path
ROOT=Path('/root/autodl-tmp/skyrl-harbor-repro')
PREVIOUS=ROOT/'reports/sft-step110-tblite-20261203'
DEST=Path('/root/autodl-fs/sft-terminal-qwen3-4b-2a800-v1/DPO_eval')
def helper():
    spec=importlib.util.spec_from_file_location('frozen_tblite_plan',PREVIOUS/'step110_tblite_plan_20261203.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--model',type=Path,required=True);ap.add_argument('--name',required=True)
    ap.add_argument('--execute',action='store_true');ap.add_argument('--shutdown-on-finish',action='store_true');ap.add_argument('--validate-only',type=Path)
    a=ap.parse_args();assert a.name.replace('-','').replace('_','').isalnum()
    m=helper()
    if a.validate_only:
        directory=a.validate_only;m.OUT=directory.parent
        print(json.dumps(m.validate_plan(m.read(directory/'plan.json'),directory)));return
    assert a.model.is_dir() and (a.model/'model.safetensors.index.json').exists() or a.model.is_dir() and (a.model/'model.safetensors').exists()
    DEST.mkdir(parents=True,exist_ok=True);directory=DEST/a.name
    assert not directory.exists(),'Use a new evaluation name; preserve prior plans/results'
    m.OUT=DEST;plan,directory=m.make_plan(a.name,a.model.resolve())
    baseline=m.read(PREVIOUS/'best78/plan.json')
    assert plan['task_ids']==baseline['task_ids'] and plan['sampling']==baseline['sampling']
    assert plan['runtime_manifest_sha256']==baseline['runtime_manifest_sha256'] and plan['template_sha256']==baseline['template_sha256']
    plan['comparison']='DPO vs fixed step78; same100 tasks and native Terminus2 protocol'
    m.write(directory/'plan.json',plan)
    command=[str(ROOT/'gpu-environment/.venv/bin/python'),str(Path(__file__).resolve()),'--model',str(a.model),'--name',a.name,'--validate-only',str(directory)]
    p=subprocess.run(command,env=m.command_env(plan['harbor_commands'][0]),capture_output=True,text=True,timeout=90)
    assert p.returncode==0,p.stderr
    validation=json.loads(p.stdout.strip().splitlines()[-1])
    # Native docker client checks the existing frozen image IDs. Never rebuild.
    frozen=m.read(ROOT/'manifests/tblite.runtime.frozen.json');images=sorted({t['image_id'] for t in frozen['tasks']})
    image_probe=subprocess.run(['docker','image','inspect',*images,'--format','{{.Id}}'],env=m.command_env(plan['harbor_commands'][0]),capture_output=True,text=True,timeout=60)
    assert image_probe.returncode==0,image_probe.stderr[-2000:]
    assert set(image_probe.stdout.splitlines())==set(images)
    validation.update(runtime_images_verified=len(images),baseline=str(PREVIOUS/'best78/summary.json'),gpu_inference_started=False)
    m.write(directory/'cpu-preflight.json',validation)
    subprocess.run([sys.executable,str(Path(__file__).with_name('tblite_compare.py')),str(directory),'--baseline-check'],check=True)
    runner=ROOT/'scripts/run_tblite_sft_eval.py'
    (directory/'provenance.json').write_text(json.dumps({'runner_sha256':hashlib.sha256(runner.read_bytes()).hexdigest(),'baseline_plan_sha256':hashlib.sha256((PREVIOUS/'best78/plan.json').read_bytes()).hexdigest(),'protocol':'unchanged step78 native JSON'},indent=2))
    print(json.dumps({'plan':str(directory),'validation':validation,'execute':a.execute}),flush=True)
    if a.execute:
        cmd=['/root/miniconda3/bin/python','-u',str(runner),str(directory),'--max-hours','4','--execute']
        # Keep shutdown after paired comparison, so the runner cannot power off
        # before the DPO result and comparison have both been written.
        if a.shutdown_on_finish:
            deadline=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=4,minutes=15)).isoformat()
            with (directory/'shutdown-guard.log').open('a') as log:
                subprocess.Popen([sys.executable,str(Path(__file__).with_name('shutdown_guard.py')),'--deadline',deadline,'--report',str(directory/'shutdown-guard.json'),'--archive',str(directory/'shutdown-guard-archive.json'),'--execute'],stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
        try:
            subprocess.run(cmd,check=True)
            subprocess.run([sys.executable,str(Path(__file__).with_name('tblite_compare.py')),str(directory)],check=True)
        finally:
            os.sync()
if __name__=='__main__':
    try:main()
    finally:
        # Includes configuration/preflight failures before the runner starts.
        if '--execute' in sys.argv and '--shutdown-on-finish' in sys.argv:
            os.sync();subprocess.run(['/bin/bash','/usr/bin/shutdown'],check=True)
