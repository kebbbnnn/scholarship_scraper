"""Web application package for browsing and matching scraped scholarships."""

from scholarship_scraper.web.server import create_web_server, serve_web_app
from scholarship_scraper.web.service import ScholarshipSnapshot, ScholarshipWebService

__all__ = [
    "ScholarshipSnapshot",
    "ScholarshipWebService",
    "create_web_server",
    "serve_web_app",
]
