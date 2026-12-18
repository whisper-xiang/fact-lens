"""Compatibility entry. Implementation lives in scripts.benchmark_originals."""
import runpy

if __name__=='__main__':
    runpy.run_module('scripts.benchmark_originals', run_name='__main__')
