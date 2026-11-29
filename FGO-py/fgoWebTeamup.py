"""Read/write the original Teamup INI format without Qt or eval."""
import ast
import os
import re
import tempfile
from pathlib import Path
from fgoTeamupParser import IniParser

DEFAULT_PATH=Path(__file__).with_name('fgoTeamup.ini')
KEYS=('skillInfo','houguInfo','masterSkill')


def validate_preset(data):
    def row(values,limits):
        return (isinstance(values,list) and len(values)==len(limits) and
                all(type(v) is int and 0<=v<=limit for v,limit in zip(values,limits)))
    if not isinstance(data,dict) or set(data)!=set(KEYS):
        raise ValueError('Invalid team fields')
    skill,hougu,master=(data[k] for k in KEYS)
    if not (isinstance(skill,list) and len(skill)==6 and all(
            isinstance(s,list) and len(s)==3 and all(row(v,(9,9,3,15)) for v in s) for s in skill)
            and isinstance(hougu,list) and len(hougu)==6 and all(row(v,(99,15)) for v in hougu)
            and isinstance(master,list) and len(master)==3 and
            all(row(v,limits) for v,limits in zip(master,((9,9,3,15),(9,9,3,15),(9,9,6,6,15))))):
        raise ValueError('Invalid team values')
    return data


def preset_names(path=DEFAULT_PATH):
    return ['DEFAULT',*IniParser(str(path)).sections()]


def read_preset(name,path=DEFAULT_PATH):
    ini=IniParser(str(path))
    if name not in ini:
        raise ValueError('Unknown preset')
    raw={k:ini[name][k] for k in KEYS}
    if any(len(v)>8192 for v in raw.values()):
        raise ValueError('Preset too large')
    return validate_preset({k:ast.literal_eval(v) for k,v in raw.items()})


def save_preset(name,data,path=DEFAULT_PATH):
    if not isinstance(name,str) or name=='DEFAULT' or not re.fullmatch(r'[\w -]{1,64}',name):
        raise ValueError('Invalid preset name')
    validate_preset(data)
    path=Path(path)
    ini=IniParser(str(path))
    ini[name]={k:repr(data[k]).replace(' ','') for k in KEYS}
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.teamup-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w') as f:
            ini.write(f)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return name
