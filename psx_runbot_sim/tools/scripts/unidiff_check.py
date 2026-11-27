# Usage: python unidiff_check.py <bare repo> <base ref> <branch ref>
# Reproduces the path handling of the exported check_security step on a real git diff.
import subprocess, re, sys
from unidiff import PatchSet
repo = sys.argv[1]
diff = subprocess.run(['git', '-C', repo, 'diff', f'{sys.argv[2]}..{sys.argv[3]}', '--', '*.py', '*.xml', '*.js'], capture_output=True, text=True).stdout
for patched_file in PatchSet(diff.split('\n')):
    target_file = patched_file.target_file
    patcher_file_path = target_file[:2] if target_file.startswith('b/') else target_file   # as exported
    file_path = '%s/%s' % ('psae-dunewave', patcher_file_path)
    file_type = file_path.split('.')[-1]
    fixed = target_file[2:] if target_file.startswith('b/') else target_file
    print(f'target_file={target_file!r} -> file_path={file_path!r} file_type={file_type!r} | with [2:]: type={fixed.split(".")[-1]!r}')
    added = [l.value for h in patched_file for l in h if l.is_added]
    print('   eval( in added lines:', any(re.search(r'(safe_|\b)eval\(', v) for v in added))
