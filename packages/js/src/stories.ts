import type { SoftBotPyClient } from "./client.js";

export type StoryPrivacy = "everyone" | "contacts" | "close_friends";

export class StoriesAPI {
  constructor(private readonly client: SoftBotPyClient) {}

  post(params: { media: string; caption?: string; periodHours?: 6 | 12 | 24 | 48; privacy?: StoryPrivacy }) {
    const method = this.client.platform === "rubika" ? "addStory" : "stories.sendStory";
    return this.client.call(method, {
      media: params.media,
      caption: params.caption,
      period: (params.periodHours ?? 24) * 3600,
      privacy: params.privacy ?? "everyone",
    });
  }

  edit(storyId: string, caption?: string) {
    const method = this.client.platform === "rubika" ? "editStory" : "stories.editStory";
    return this.client.call(method, { story_id: storyId, caption });
  }

  delete(storyIds: string[]) {
    const method = this.client.platform === "rubika" ? "deleteStory" : "stories.deleteStories";
    return this.client.call(method, { story_ids: storyIds });
  }

  list(peerId: string | number) {
    const method = this.client.platform === "rubika" ? "getStories" : "stories.getPeerStories";
    return this.client.call(method, { peer_id: String(peerId) });
  }

  getViews(storyId: string) {
    const method = this.client.platform === "rubika" ? "getStoryViewers" : "stories.getStoryViewsList";
    return this.client.call(method, { story_id: storyId });
  }

  react(peerId: string | number, storyId: string, emoji: string) {
    const method = this.client.platform === "rubika" ? "reactStory" : "stories.sendReaction";
    return this.client.call(method, { peer_id: String(peerId), story_id: storyId, emoji });
  }
}
