from __future__ import annotations

from typing import Any, Literal, Optional

from .client import AsyncSoftBotPyClient

StoryPrivacy = Literal["everyone", "contacts", "close_friends"]


class StoriesAPI:
    def __init__(self, client: AsyncSoftBotPyClient) -> None:
        self._client = client

    async def post(
        self,
        media: str,
        *,
        caption: Optional[str] = None,
        period_hours: int = 24,
        privacy: StoryPrivacy = "everyone",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "media": media,
            "period": period_hours * 3600,
            "privacy": privacy,
        }
        if caption:
            payload["caption"] = caption
        method = "addStory" if self._client.platform == "rubika" else "stories.sendStory"
        return await self._client.call(method, payload)

    async def edit(self, story_id: str, *, caption: Optional[str] = None) -> dict[str, Any]:
        method = "editStory" if self._client.platform == "rubika" else "stories.editStory"
        return await self._client.call(method, {"story_id": story_id, "caption": caption})

    async def delete(self, story_ids: list[str]) -> bool:
        method = "deleteStory" if self._client.platform == "rubika" else "stories.deleteStories"
        await self._client.call(method, {"story_ids": story_ids})
        return True

    async def list(self, peer_id: str | int) -> dict[str, Any]:
        method = "getStories" if self._client.platform == "rubika" else "stories.getPeerStories"
        return await self._client.call(method, {"peer_id": str(peer_id)})

    async def get_views(self, story_id: str) -> dict[str, Any]:
        method = "getStoryViewers" if self._client.platform == "rubika" else "stories.getStoryViewsList"
        return await self._client.call(method, {"story_id": story_id})

    async def react(self, peer_id: str | int, story_id: str, emoji: str) -> bool:
        method = "reactStory" if self._client.platform == "rubika" else "stories.sendReaction"
        await self._client.call(method, {"peer_id": str(peer_id), "story_id": story_id, "emoji": emoji})
        return True
