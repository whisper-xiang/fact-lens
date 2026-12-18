"""Compatibility entry. Implementation lives in scripts.migrate."""
import runpy

if __name__=='__main__':
    runpy.run_module('scripts.migrate', run_name='__main__')
