import os
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("API_KEY")


class Article:
    """بتخزن بيانات خبر واحد"""
    def __init__(self, title, source, author, published_at, url):
        self.title = title
        self.source = source
        self.author = author or "Unknown"
        self.published_at = published_at[:10]  
        self.url = url

    def __str__(self):
        return (
            f"{self.title}\n"
            f"   Source : {self.source}\n"
            f"   Author : {self.author}\n"
            f"   Date   : {self.published_at}\n"
            f"   Link   : {self.url}"
        )


class NewsReport:
    """بتجمع الأخبار وتطبع الملخص"""
    def __init__(self, category, articles):
        self.category = category
        self.articles = articles

    def summary(self):
        print("=" * 50)
        print(f"  Top {len(self.articles)} headlines - {self.category.title()}")
        print("=" * 50)
        for i, article in enumerate(self.articles, start=1):
            print(f"{i}. {article}\n")


def get_news(category="technology", limit=5):
    url = "https://newsapi.org/v2/top-headlines"
    params = {"country": "us", "category": category, "pageSize": limit}
    headers = {"X-Api-Key": API_KEY}

    response = requests.get(url, params=params, headers=headers)
    response.raise_for_status()
    data = response.json()

    articles = [
        Article(
            title=item["title"],
            source=item["source"]["name"],
            author=item["author"],
            published_at=item["publishedAt"],
            url=item["url"],
        )
        for item in data["articles"]
    ]
    return NewsReport(category, articles)


if __name__ == "__main__":
    category = input("Category (business, sports, technology, health, science): ")
    try:
        report = get_news(category)
        report.summary()
    except requests.exceptions.HTTPError:
        print("Invalid API key or bad category.")