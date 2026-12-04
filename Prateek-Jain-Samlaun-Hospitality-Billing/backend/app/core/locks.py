import asyncio
from contextlib import asynccontextmanager

# Process-wide lock for invoice/receipt numbering and multi-row writes.
_write_lock = asyncio.Lock()


@asynccontextmanager
async def sheet_write_lock():
    async with _write_lock:
        yield
