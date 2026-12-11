import asyncio
import json
import logging
import os
from typing import Any, Optional
from app.mcp.protocol import MCPTool, MCPToolCallResult

logger = logging.getLogger("jarvis.mcp.client")


class MCPClient:
    """
    Asynchronous Model Context Protocol (MCP) client communicating via JSON-RPC 2.0 over stdio.
    """

    def __init__(self, name: str, command: list[str], env: Optional[dict[str, str]] = None):
        self.name = name
        self.command = command
        self.env = env or os.environ.copy()
        self._process: Optional[asyncio.subprocess.Process] = None
        self._req_id = 0
        self._lock = asyncio.Lock()
        self._lifecycle_lock = asyncio.Lock()
        self._reader: Optional[asyncio.Task] = None
        self._pending: dict[int, asyncio.Future] = {}

    @property
    def is_connected(self) -> bool:
        return (self._process is not None and self._process.returncode is None
                and self._reader is not None and not self._reader.done())

    async def connect(self) -> None:
        """
        Spawn MCP server subprocess and perform JSON-RPC handshake.
        """
        async with self._lifecycle_lock:
            if self.is_connected:
                return
            await self._close()
            try:
                await self._connect()
            except (Exception, asyncio.CancelledError):
                await self._close()
                raise

    async def _connect(self) -> None:
        logger.info("Connecting to MCP server '%s' via %s", self.name, self.command)
        self._process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=None,
            env=self.env
        )
        self._reader = asyncio.create_task(self._read_responses(self._process.stdout))

        # 1. Send initialize request
        init_response = await self._send_request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "clientInfo": {"name": "JarvisAssistant", "version": "1.0.0"}
        })
        logger.info("MCP server '%s' initialized: %s", self.name, init_response)

        # 2. Send initialized notification
        await self._send_notification("notifications/initialized", {})

    async def disconnect(self) -> None:
        """
        Cleanly terminate the MCP server subprocess.
        """
        async with self._lifecycle_lock:
            await self._close()

    async def _close(self) -> None:
        process, self._process = self._process, None
        if not process:
            return

        logger.info("Disconnecting from MCP server '%s'", self.name)
        if self._reader is not None:
            self._reader.cancel()
            await asyncio.gather(self._reader, return_exceptions=True)
            self._reader = None
        self._fail_pending("disconnected")
        if process.stdin:
            process.stdin.close()
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()

    def _fail_pending(self, reason: str) -> None:
        for future in self._pending.values():
            if not future.done():
                future.set_exception(RuntimeError(f"MCP server '{self.name}': {reason}"))
        self._pending.clear()

    async def _read_responses(self, stdout: asyncio.StreamReader) -> None:
        try:
            async for line in stdout:
                response = json.loads(line)
                if not isinstance(response, dict) or "method" in response:
                    continue
                request_id = response.get("id")
                if type(request_id) is not int:
                    continue
                future = self._pending.get(request_id)
                if future is None or future.done():
                    continue
                if "error" in response:
                    err = response["error"]
                    future.set_exception(RuntimeError(f"MCP server error ({err.get('code')}): {err.get('message')}"))
                elif "result" in response:
                    future.set_result(response["result"])
                else:
                    future.set_exception(RuntimeError("MCP response missing result or error"))
        except Exception as exc:
            self._fail_pending(f"could not read response: {exc}")
        else:
            self._fail_pending("closed connection unexpectedly")

    async def list_tools(self) -> list[MCPTool]:
        """
        Query available tools from the MCP server.
        """
        response = await self._send_request("tools/list", {})
        tools_data = response.get("tools", []) if isinstance(response, dict) else []
        
        tools = []
        for t in tools_data:
            tools.append(MCPTool(
                name=t.get("name", ""),
                description=t.get("description", ""),
                inputSchema=t.get("inputSchema", {})
            ))
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> MCPToolCallResult:
        """
        Invoke a specific tool on the MCP server.
        """
        response = await self._send_request("tools/call", {
            "name": name,
            "arguments": arguments
        })

        content = response.get("content", []) if isinstance(response, dict) else []
        is_error = response.get("isError", False) if isinstance(response, dict) else False

        return MCPToolCallResult(content=content, isError=is_error)

    async def _send_request(self, method: str, params: dict[str, Any]) -> Any:
        self._req_id += 1
        request_id = self._req_id
        future = asyncio.get_running_loop().create_future()
        try:
            async with self._lock:
                if not self.is_connected or not self._process or not self._process.stdin:
                    raise RuntimeError(f"MCP server '{self.name}' is not connected.")
                payload = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
                self._pending[request_id] = future
                self._process.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
                await self._process.stdin.drain()
            return await future
        finally:
            self._pending.pop(request_id, None)
            if future.done() and not future.cancelled():
                future.exception()  # consume a reader error even if the write also failed

    async def _send_notification(self, method: str, params: dict[str, Any]) -> None:
        async with self._lock:
            if not self.is_connected or not self._process or not self._process.stdin:
                return

            notification = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params
            }
            raw = json.dumps(notification) + "\n"
            self._process.stdin.write(raw.encode("utf-8"))
            await self._process.stdin.drain()
