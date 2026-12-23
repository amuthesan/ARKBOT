"""Compile the portable firmware planner and compare all joints with the simulator."""
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'ARKBOT_SIM_2027'))
from arkbot.steering import Walker

with tempfile.TemporaryDirectory() as directory:
    exe=Path(directory)/'controller'
    subprocess.run([os.environ.get('CXX','c++'),'-std=c++17','-Wall','-Wextra','-Werror',
                    '-Iinclude','checks/controller.cpp','-o',str(exe)],cwd=root,check=True)
    cases=[(1,0,0),(0,0,0),(0,-1,0),(.6,.3,.4),(0,0,-1),(-1,0,0),(0,0,0)]
    commands=np.repeat(cases,[272,60,136,165,137,129,60],axis=0)
    text=''.join(' '.join(map(str,c))+'\n' for c in commands)
    result=subprocess.run([exe],input=text,text=True,check=True,capture_output=True)
    actual=np.array([list(map(float,line.split())) for line in result.stdout.splitlines()])
    walker=Walker()
    rows=[]
    for c in commands:
        walker.step_drive(c)
        assert not walker.fault
        rows.append([*walker.xy,walker.heading,*walker.angles.flatten()])
    expected=np.array(rows)
    delta=np.abs(actual-expected)
    print(f'{len(rows)} ticks, max position error {delta[:,:2].max():.5f} mm, '
          f'max joint error {delta[:,3:].max():.5f} degrees')
    np.testing.assert_allclose(actual[:,:3],expected[:,:3],atol=.003,rtol=0)
    np.testing.assert_allclose(actual[:,3:],expected[:,3:],atol=.05,rtol=0)
