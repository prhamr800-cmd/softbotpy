import type { SoftBotPyClient } from "./client.js";

export interface BotContext {
  client: SoftBotPyClient;
  chatId: string;
  messageId: string;
  text: string;
  callbackId?: string;
  callbackData?: string;
  raw: Record<string, unknown>;
  reply: (text: string, parseMode?: string) => Promise<unknown>;
  answer: (text?: string, showAlert?: boolean) => Promise<unknown>;
}

export type BotHandler = (ctx: BotContext) => Promise<unknown> | unknown;

export class SoftBotPyBot {
  private readonly commands = new Map<string, BotHandler>();
  private readonly messages: Array<{ rx?: RegExp; fn: BotHandler }> = [];
  private readonly callbacks: Array<{ rx: RegExp; fn: BotHandler }> = [];

  constructor(public readonly client: SoftBotPyClient) {}

  command(name: string, fn: BotHandler): this {
    this.commands.set(name.replace(/^\//, "").toLowerCase(), fn);
    return this;
  }

  onMessage(filter: RegExp | BotHandler, fn?: BotHandler): this {
    if (typeof filter === "function") {
      this.messages.push({ fn: filter });
    } else if (fn) {
      this.messages.push({ rx: filter, fn });
    }
    return this;
  }

  onCallback(pattern: string | RegExp, fn: BotHandler): this {
    const rx = pattern instanceof RegExp ? pattern : new RegExp(pattern);
    this.callbacks.push({ rx, fn });
    return this;
  }

  async dispatch(update: Record<string, unknown>): Promise<void> {
    const cb = update.callback_query as Record<string, unknown> | undefined;
    if (cb) {
      const msg = (cb.message ?? {}) as Record<string, unknown>;
      const chat = (msg.chat ?? {}) as Record<string, unknown>;
      const data = String(cb.data ?? "");
      const ctx: BotContext = {
        client: this.client,
        chatId: String(chat.id ?? ""),
        messageId: String(msg.message_id ?? ""),
        text: String(msg.text ?? ""),
        callbackId: String(cb.id ?? ""),
        callbackData: data,
        raw: update,
        reply: (text, parseMode) => this.client.sendMessage({ chatId: String(chat.id ?? ""), text, parseMode }),
        answer: (text = "", showAlert = false) =>
          this.client.call("answerCallbackQuery", { callback_query_id: String(cb.id ?? ""), text, show_alert: showAlert }),
      };
      for (const entry of this.callbacks) {
        if (entry.rx.test(data)) await entry.fn(ctx);
      }
      return;
    }

    const msg = (update.message ?? update.new_message) as Record<string, unknown> | undefined;
    if (!msg) return;
    const chat = (msg.chat ?? {}) as Record<string, unknown>;
    const chatId = String(chat.id ?? msg.chat_id ?? "");
    const text = String(msg.text ?? "");
    const ctx: BotContext = {
      client: this.client,
      chatId,
      messageId: String(msg.message_id ?? ""),
      text,
      raw: update,
      reply: (replyText, parseMode) => this.client.sendMessage({ chatId, text: replyText, parseMode }),
      answer: async () => false,
    };
    if (text.startsWith("/")) {
      const cmd = text.slice(1).split(/\s+/)[0].split("@")[0].toLowerCase();
      const handler = this.commands.get(cmd);
      if (handler) {
        await handler(ctx);
        return;
      }
    }
    for (const entry of this.messages) {
      if (!entry.rx || entry.rx.test(text)) await entry.fn(ctx);
    }
  }
}
