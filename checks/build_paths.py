"""Keep local absolute source paths out of firmware diagnostics."""
from pathlib import Path

Import('env')
env.Append(CCFLAGS=['-ffile-prefix-map='+str(Path.home())+'=home',
                    '-ffile-prefix-map='+env.subst('$PROJECT_DIR')+'=arkbot'])
