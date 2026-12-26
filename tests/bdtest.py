# -*- coding: utf-8 -*-
"""按仓库位置导入两个前置的本地源码，测试用独立进程隔离引擎替身。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BP = os.path.join(ROOT, 'bp')


def dependency(variable, sibling, folder, marker):
    default = os.path.join(os.path.dirname(ROOT), sibling)
    source = os.path.abspath(os.environ.get(variable) or default)
    path = os.path.join(source, folder)
    if not os.path.isfile(os.path.join(path, marker)):
        raise SystemExit('Cannot find %s in %s. Set %s to the %s checkout root.' %
                         (marker, path, variable, sibling))
    return path


def setup(immersive=False):
    if sys.version_info[:2] != (2, 7) or not __debug__:
        raise SystemExit('Run the tests with Python 2.7 without -O.')
    sys.dont_write_bytecode = True
    paths = [BP, dependency('BD_FD_DIR', 'arrisFarmersDelight', 'bp',
                            'arrisFarmersDelightScripts/Api/ExtensionApi/__init__.py')]
    if immersive:
        paths.append(dependency('BD_DIEGESIS_DIR', 'netease-diegesis', 'tests',
                                'test_diegesis_vanilla_table.py'))
    sys.path[:0] = paths
    return BP
