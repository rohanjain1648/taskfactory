
import json, os, shutil, subprocess, sys
m = json.load(open("/mut/manifest.json"))
os.chdir(m["workdir"])
subprocess.run(["git", "apply", "--whitespace=nowarn", "/mut/solution.patch"], check=True)
subprocess.run(["cp", "-r", "/mut/feature/.", m["test_dir"] + "/"], check=True)
def run_tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--color=no", *m["f2p"]],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    return r.returncode
results = {}
for mid, entry in m["mutants"].items():
    target = entry["file"]
    backup = "/tmp/orig_" + target.replace("/", "_")
    shutil.copy(target, backup)
    shutil.copy("/mut/" + entry["path"], target)
    try:
        rc = run_tests()
    except subprocess.TimeoutExpired:
        rc = -1
    shutil.copy(backup, target)
    results[mid] = rc
json.dump(results, open("/mut/results.json", "w"), indent=1)
