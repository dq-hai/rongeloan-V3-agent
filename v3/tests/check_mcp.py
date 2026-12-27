import asyncio,sys
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    params=StdioServerParameters(command=sys.executable,args=['-m','server.mcp_stdio'])
    async with stdio_client(params) as (a,b), ClientSession(a,b) as s:
        await s.initialize()
        tools=[t.name for t in (await s.list_tools()).tools]
        assert len(tools)==4
        print(tools)
        for name,params in zip(tools,[{},dict(application_id='RE260145'),{},dict(question='补件')]):
            r=await s.call_tool(name,params)
            assert not r.isError,r
            print(name, r.content[0].text[:90])
asyncio.run(main())
