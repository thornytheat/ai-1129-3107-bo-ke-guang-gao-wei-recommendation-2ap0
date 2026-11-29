import argparse
import json
import sys

from .settings import TITLE,WORKBENCH,case_records,read_json,source_records
from .flow import replay,run_search,sample_case
from .brief_parser.contracts import RequestError
from .rebooking.service import FileStore,RebookingLedger

STAGES=('request','snapshot','recall','eligibility','ranking','audit','rebooking')


def parser():
    arguments=argparse.ArgumentParser(description=TITLE)
    commands=arguments.add_subparsers(dest='command',required=True)
    commands.add_parser('cases',help='列出内置单据')
    search=commands.add_parser('search',help='运行单据并输出业务复核单')
    search.add_argument('case',nargs='?',default='primary')
    search.add_argument('--stage',choices=STAGES,default='audit')
    search.add_argument('--ledger',help='指定业务台账 JSON')
    inspect=commands.add_parser('inspect',help='从外部 JSON 读取查询表单')
    inspect.add_argument('request')
    inspect.add_argument('--ledger',help='指定业务台账 JSON')
    inspect.add_argument('--stage',choices=STAGES,default='audit')
    assess=commands.add_parser('evaluate',help='与过滤后的关键词基线比较')
    assess.add_argument('--cutoff',type=int,default=5)
    assess.add_argument('--ledger',help='指定业务台账 JSON')
    confirm=commands.add_parser('confirm',help='确认当前改签清单并落盘')
    confirm.add_argument('request')
    confirm.add_argument('--ledger',help='指定业务台账 JSON')
    confirm.add_argument('--store',help='确认台账目录')
    rebook=commands.add_parser('rebook',help='按确认台账回放改签清单')
    rebook.add_argument('request')
    rebook.add_argument('--store',help='确认台账目录')
    rebook.add_argument('--ledger',help='指定业务台账 JSON')
    return arguments


def _store(options):
    return FileStore(options.store or WORKBENCH/'rebooking')


def execute(options):
    if options.command=='cases':
        return [{key:entry[key] for key in ('key','label','request')} for entry in case_records()]
    source=source_records(getattr(options,'ledger',None))
    if options.command=='evaluate':
        return replay(case_records(),source,options.cutoff)
    if options.command in ('confirm','rebook'):
        return _rebooking(options,source)
    request=read_json(options.request) if options.command=='inspect' else sample_case(options.case)['request']
    return run_search(request,source).stage(options.stage)


def _rebooking(options,source):
    from .brief_parser.service import parse
    from .episode_inventory.service import snapshot
    from .audience_overlap.service import retrieve
    from .sponsor_exclusion.service import assess
    from .campaign_pacing.service import select
    order=parse(read_json(options.request))
    ledger=RebookingLedger(_store(options))
    if options.command=='rebook':
        return ledger.replay(order).as_receipt()
    view=snapshot(source,order.as_of)
    qualified=assess(order,view,retrieve(order,view))
    return ledger.confirm(order,view,qualified,select(order,qualified)).as_receipt()


def main(argv=None):
    options=parser().parse_args(argv)
    try:
        report=execute(options)
    except RequestError as error:
        print(json.dumps({'code':'REQUEST_INVALID','fields':error.errors},ensure_ascii=False),file=sys.stderr)
        return 2
    except (ValueError,KeyError,OSError) as error:
        print(json.dumps({'code':'OPERATION_FAILED','reason':str(error)},ensure_ascii=False),file=sys.stderr)
        return 2
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
    return 0


if __name__=='__main__':
    sys.exit(main())
