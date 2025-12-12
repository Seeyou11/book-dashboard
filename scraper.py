import sqlite3
import time
from dataclasses import dataclass
from typing import Iterable, List, Optional
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://books.toscrape.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
}
MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds


@dataclass
class Book:
    title: str
    price: float
    availability: str
    rating: int
    product_url: str


def _rating_from_class(tag) -> int:
    """Convert 'star-rating Four' -> 4."""
    cls = tag.get("class", [])
    mapping = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
    for name in mapping:
        if name in cls:
            return mapping[name]
    return 0


def _parse_book(article) -> Optional[Book]:
    title_tag = article.select_one("h3 a")
    price_tag = article.select_one(".price_color")
    availability_tag = article.select_one(".availability")
    rating_tag = article.select_one(".star-rating")

    if not (title_tag and price_tag and availability_tag and rating_tag):
        return None

    title = title_tag.get("title", "").strip()

    price_match = re.search(r"[\d.]+", price_tag.text)
    if not price_match:
        return None
    price = float(price_match.group())

    availability = availability_tag.get_text(strip=True)
    rating = _rating_from_class(rating_tag)
    product_href = title_tag.get("href", "")
    product_url = urljoin(f"{BASE_URL}/catalogue/", product_href)

    return Book(
        title=title,
        price=price,
        availability=availability,
        rating=rating,
        product_url=product_url,
    )


def _fetch_page(url: str, verbose: bool = False) -> BeautifulSoup:
    last_exc: Optional[Exception] = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if verbose:
                print(
                    f"GET {url} -> {resp.status_code}, {len(resp.text)} bytes (try {attempt})"
                )
            resp.raise_for_status()
            return BeautifulSoup(resp.text, "html.parser")
        except Exception as exc:
            last_exc = exc
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)
            else:
                if verbose:
                    print(f"Failed to fetch {url} after {attempt} attempts: {exc}")
                raise last_exc
    raise RuntimeError(f"Failed to fetch {url}")


def scrape_books(verbose: bool = False) -> List[Book]:
    """Scrape all pages from books.toscrape.com."""
    books: List[Book] = []
    next_url = BASE_URL
    page_index = 1

    while next_url:
        try:
            soup = _fetch_page(next_url, verbose=verbose)
        except Exception:
            # Stop scraping on persistent fetch errors; return what we have
            break
        products = soup.select(".product_pod")
        if verbose:
            print(f"Parsed page {page_index}: found {len(products)} products")
            if page_index == 1 and len(products) == 0:
                with open("debug_first_page.html", "w", encoding="utf-8") as f:
                    f.write(str(soup))
                print(
                    "Saved first page HTML to debug_first_page.html for inspection (no products found)."
                )
        for article in products:
            book = _parse_book(article)
            if book:
                books.append(book)

        next_link = soup.select_one("li.next a")
        if next_link and next_link.get("href"):
            href = next_link["href"]
            if "catalogue" in next_url:
                next_url = f"{BASE_URL}/catalogue/{href}"
            else:
                next_url = f"{BASE_URL}/{href}"
        else:
            next_url = None
        page_index += 1

    return books


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            price REAL NOT NULL,
            availability TEXT NOT NULL,
            rating INTEGER NOT NULL,
            product_url TEXT UNIQUE
        );
        """
    )
    conn.commit()


def save_books(conn: sqlite3.Connection, books: Iterable[Book]) -> int:
    """Insert or replace books, returning number upserted."""
    rows = [
        (b.title, b.price, b.availability, b.rating, b.product_url) for b in books
    ]
    if not rows:
        return 0

    conn.executemany(
        """
        INSERT INTO books (title, price, availability, rating, product_url)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(product_url) DO UPDATE SET
            title=excluded.title,
            price=excluded.price,
            availability=excluded.availability,
            rating=excluded.rating;
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def scrape_and_store(db_path: str, verbose: bool = False) -> int:
    conn = sqlite3.connect(db_path)
    try:
        init_db(conn)
        books = scrape_books(verbose=verbose)
        return save_books(conn, books)
    finally:
        conn.close()


if __name__ == "__main__":
    start = time.time()
    # Verbose to help diagnose issues when run standalone
    count = scrape_and_store("database.db", verbose=True)
    duration = time.time() - start
    print(f"Scraped {count} books in {duration:.1f}s")

