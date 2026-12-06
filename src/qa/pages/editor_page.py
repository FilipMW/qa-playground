from playwright.sync_api import Page

from qa.models.conduit import ArticleForResponse, ArticleInCreate, ArticleInResponse
from qa.pages.base_page import BasePage


class EditorPage(BasePage):
    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.title = page.get_by_placeholder("Article Title")
        self.description = page.get_by_placeholder("What's this article about?")
        self.body = page.get_by_placeholder("Write your article (in markdown)")
        self.tags = page.get_by_placeholder("Enter tags")
        self.publish = page.get_by_role("button", name="Publish Article")

    def open(self) -> "EditorPage":
        self.page.goto("/editor")
        return self

    def publish_article(self, article: ArticleInCreate) -> ArticleForResponse:
        """Fills the form, publishes, and returns the created article from the API response."""
        self.title.fill(article.title)
        self.description.fill(article.description)
        self.body.fill(article.body)
        for tag in article.tag_list or []:
            self.tags.fill(tag)
            self.tags.press("Enter")

        # The app redirects to "/" before its POST finishes, so waiting on the URL isn't enough:
        # navigating away too early cancels the request. Wait for the API response itself.
        with self.page.expect_response(
            lambda r: r.url.endswith("/api/articles") and r.request.method == "POST"
        ) as response_info:
            self.publish.click()
        response = response_info.value
        if response.status != 201:
            raise AssertionError(f"publish failed: {response.status} {response.text()}")
        return ArticleInResponse.model_validate(response.json()).article
