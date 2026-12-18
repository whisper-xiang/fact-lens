"""Compatibility entry. Implementation lives in scripts.verify_cutover."""
import runpy

if __name__=='__main__':
    runpy.run_module('scripts.verify_cutover', run_name='__main__')
