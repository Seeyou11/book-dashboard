import asyncio
import os
import sqlite3
from typing import List, Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from scraper import Book, init_db, save_books, scrape_books

DB_PATH = os.environ.get("BOOK_DB_PATH", "database.db")
SCRAPE_INTERVAL_SECONDS = 30 * 60

app = FastAPI(title="Book Dashboard", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_db():
    conn = get_conn()
    try:
        init_db(conn)
    finally:
        conn.close()


def query_books(
    rating: Optional[int] = None,
    price_min: Optional[float] = None,
    price_max: Optional[float] = None,
) -> List[dict]:
    conn = get_conn()
    try:
        query = "SELECT title, price, availability, rating, product_url FROM books WHERE 1=1"
        params = []
        if rating is not None:
            query += " AND rating = ?"
            params.append(rating)
        if price_min is not None:
            query += " AND price >= ?"
            params.append(price_min)
        if price_max is not None:
            query += " AND price <= ?"
            params.append(price_max)

        query += " ORDER BY title ASC"
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.get("/books")
def get_books(
    rating: Optional[int] = Query(None, ge=1, le=5),
    price_min: Optional[float] = Query(None, ge=0),
    price_max: Optional[float] = Query(None, ge=0),
):
    return query_books(rating=rating, price_min=price_min, price_max=price_max)


async def run_scrape() -> int:
    loop = asyncio.get_running_loop()
    # Run blocking scraper in thread to avoid blocking event loop
    books = await loop.run_in_executor(None, scrape_books)
    conn = get_conn()
    try:
        return save_books(conn, books)
    finally:
        conn.close()


async def scraper_loop():
    """Background loop scraping every SCRAPE_INTERVAL_SECONDS."""
    while True:
        try:
            count = await run_scrape()
            print(f"[scraper] Saved {count} books")
        except Exception as exc:  # pragma: no cover - background logging
            print(f"[scraper] Error: {exc}")
        await asyncio.sleep(SCRAPE_INTERVAL_SECONDS)


@app.on_event("startup")
async def startup_event():
    ensure_db()
    # Kick off initial scrape immediately
    asyncio.create_task(run_scrape())
    # Start periodic scraper
    asyncio.create_task(scraper_loop())


@app.get("/")
def root():
    return FileResponse("static/index.html")


app.mount("/static", StaticFiles(directory="static"), name="static")


# For debugging convenience
@app.get("/health")
def health():
    return {"status": "ok"}

