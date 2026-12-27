"""Local, read-only MCP adapter over the isolated demo repository."""
from mcp.server.fastmcp import FastMCP
from .core import init, read, overview
from .agent import inspect,retrieve,data_tool

server=FastMCP('rongedai-demo-readonly')

@server.tool()
def portfolio_summary()->dict:
    """读取演示库的待办、逾期和受理趋势。"""
    return overview(read()[1])

@server.tool()
def check_application(application_id:str)->dict:
    """核对单笔模拟申请，返回材料缺口和经营负担。"""
    return inspect(application_id)

@server.tool()
def overdue_queue()->dict:
    """读取尚未跟进的逾期模拟申请。"""
    facts,ids,_=data_tool('late','未跟进','')
    return dict(facts=facts,ids=ids)

@server.tool()
def lookup_handbook(question:str)->list:
    """检索内部演示手册。"""
    return retrieve(question[:350])

if __name__=='__main__':
    init()
    server.run(transport='stdio')

