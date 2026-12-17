"""Switches for the new search entry, research handoff, and evidence write-back."""
import os

_NAMES={'fact_search':'FACTLENS_FACT_SEARCH','from_search':'FACTLENS_FROM_SEARCH','writeback':'FACTLENS_WRITEBACK'}

def on(name):
    return os.getenv(_NAMES[name],'')=='1'

def public():
    return {name:on(name) for name in _NAMES}
