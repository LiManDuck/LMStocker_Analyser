"""复制冻结的弱转强信号，按统一的次日开盘重新计价，不改旧批次。"""
import argparse
import json
from datetime import datetime

from scripts.study.run_factor_study import STUDIES
from scripts.study.run_reference_study import from_snapshot
from src.analysis.factor_report import report
from src.analysis.factor_audit import audit
from src.analysis.research_signals import WEAK


def run(name, source):
    root = STUDIES/name
    path = root.with_suffix('.sqlite3')
    db = from_snapshot(STUDIES/(source+'.sqlite3'),path)
    specs = json.loads(db.execute("SELECT body FROM base.meta WHERE key='versions'").fetchone()[0])
    db.execute("INSERT INTO signals SELECT * FROM base.signals WHERE strategy=?", (WEAK,))
    db.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)", [
        (k,json.dumps(v)) for k,v in dict(versions={WEAK:specs[WEAK]},origin=source,
                                        created=datetime.now().isoformat()).items()])
    db.commit()
    db.close()
    report(path,root)
    audit(path,root,root)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True)
    parser.add_argument('--source',default='rank-p5-20261216')
    args=parser.parse_args()
    run(args.run,args.source)
