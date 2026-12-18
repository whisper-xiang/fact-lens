"""Compatibility entry. Implementation lives in scripts.baseline."""
import runpy

if __name__=='__main__':
    runpy.run_module('scripts.baseline', run_name='__main__')
