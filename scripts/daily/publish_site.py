"""两个 LaunchAgent 共用的 Worker 部署入口。"""
import os
import shutil
import subprocess
from pathlib import Path

from scripts import ROOT
from scripts.daily.timing import elapsed, start_timer

# 在行情脚本禁用数据代理之前保存部署环境。
PUBLISH_ENV = dict(os.environ)
# 竞价与收盘发布复用已验证版本，避免临近开盘解析到刚发布的新版本。
WRANGLER_PACKAGE = "wrangler@4.173.1"
FRONT_DIR = str(ROOT.parent / 'LMStocker_front')


def deploy(directory, log):
    env = PUBLISH_ENV.copy()
    npx = shutil.which('npx', path=env.get('PATH'))
    if not npx:
        bins = list((Path.home()/'.nvm/versions/node').glob('*/bin/npx'))
        if bins:
            npx = str(max(bins,key=lambda p:p.stat().st_mtime))
    if not npx:
        log.error("找不到 npx，请检查 LaunchAgent 的 PATH")
        return False
    env['PATH'] = str(Path(npx).parent)+os.pathsep+env.get('PATH','')
    started = start_timer()
    try:
        r = subprocess.run([npx,'--prefer-offline',WRANGLER_PACKAGE,'deploy'],cwd=directory,env=env,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=600)
    except (OSError,subprocess.TimeoutExpired) as exc:
        log.error("发布异常 %s",exc)
        return False
    finally:
        log.info('Cloudflare 发布耗时 %s', elapsed(started))
    for line in r.stdout.splitlines()[-10:]:
        log.info('%s',line)
    if r.returncode:
        log.error("Worker 发布失败，请检查 Wrangler 登录状态与网络。")
    return r.returncode==0
