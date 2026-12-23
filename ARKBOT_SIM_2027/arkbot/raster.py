"""Local CPU renderer. No GPU context or server required."""
from ctypes import CDLL, c_int, c_void_p, c_float
from pathlib import Path
import os
import subprocess
import numpy as np
from PySide6.QtGui import QImage
from .model import MESH

source = Path(__file__).with_suffix('.cpp')
library = source.with_name('_raster.so')


def load():
    if not library.exists() or library.stat().st_mtime < source.stat().st_mtime:
        temp = library.with_suffix(f'.{os.getpid()}.so')
        subprocess.run(['c++','-std=c++17','-O3','-shared','-fPIC',str(source),'-o',str(temp)],check=True)
        temp.replace(library)
    lib = CDLL(str(library))
    lib.triangles.argtypes = [c_int,c_int,c_void_p,c_void_p,c_void_p,c_int,c_void_p,c_int]
    lib.edges.argtypes = [c_int,c_int,c_void_p,c_void_p,c_float]
    lib.triangles.restype = lib.edges.restype = None
    return lib


class Renderer:
    def __init__(self):
        self.lib = load()
        self.mesh = {k:np.ascontiguousarray(v,dtype='f') for k,v in MESH.items()}
        if any(v.shape[1:]!=(3,3) or not np.isfinite(v).all() for v in self.mesh.values()):
            raise ValueError('Invalid mesh data')

    def draw(self,w,h,project,scene,scale):
        self.pixels=np.zeros((h,w),np.uint32)
        z=np.full((h,w),-1e9,'f')
        ptr=self.pixels.ctypes.data
        for key,transform,color in scene:
            data=self.mesh[key]
            m=np.ascontiguousarray(project@transform,dtype='f')
            self.lib.triangles(w,h,ptr,z.ctypes.data,data.ctypes.data,len(data),m.ctypes.data,color)
        self.lib.edges(w,h,ptr,z.ctypes.data,scale)
        return QImage(self.pixels.data,w,h,w*4,QImage.Format.Format_ARGB32)
