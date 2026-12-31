import { randomBytes } from "node:crypto";
import { SoftBotPyError } from "./errors.js";
import {
  RUBIKA_API_URL,
  RUBIKA_CLIENT_META,
  deriveRubikaSecret,
  isValidOtp,
  makeTmpAuth,
  maskSession,
  normalizePhone,
  rubikaDecrypt,
  rubikaEncrypt,
} from "./ops.js";
import type { AuthChallenge, SessionHandle, SoftBotPyClientOptions } from "./types.js";

export class SessionAuth {
  private readonly challenges = new Map<string, AuthChallenge>();
  private lastSession: string;
  private tgClient: { disconnect(): Promise<void>; session: { save(): string } } | null = null;
  private tgResolveCode: ((code: string) => void) | null = null;
  private tgResolvePassword: ((pw: string) => void) | null = null;
  private tgSignInTask: Promise<void> | null = null;

  constructor(private readonly opts: SoftBotPyClientOptions) {
    this.lastSession = opts.session ?? "";
  }

  async close(): Promise<void> {
    if (this.tgClient) {
      await this.tgClient.disconnect().catch(() => {});
      this.tgClient = null;
    }
  }

  exportSession(): string {
    if (this.tgClient) this.lastSession = this.tgClient.session.save();
    if (!this.lastSession) {
      throw new SoftBotPyError("AUTH_INVALID", "no active session to export", this.opts.platform);
    }
    return this.opts.sessionVault ? this.opts.sessionVault.seal(this.lastSession) : this.lastSession;
  }

  private wrapHandle(raw: string, extra?: { userId?: string; phone?: string }): SessionHandle {
    this.lastSession = raw;
    const token = this.opts.sessionVault ? this.opts.sessionVault.seal(raw) : raw;
    return {
      platform: this.opts.platform,
      sessionToken: token,
      maskedId: maskSession(token),
      encrypted: Boolean(this.opts.sessionVault),
      userId: extra?.userId,
      phone: extra?.phone,
    };
  }

  async sendCode(params: { phone?: string } = {}): Promise<AuthChallenge> {
    const plat = this.opts.platform;
    const phone = normalizePhone(params.phone ?? this.opts.phone ?? "", plat);
    if (!phone) throw new SoftBotPyError("AUTH_INVALID", "phone number required", plat);
    if (plat === "soroush") throw new SoftBotPyError("AUTH_INVALID", "soroush+ has no phone otp flow", plat);

    if (plat === "telegram") {
      if (!this.opts.apiId || !this.opts.apiHash) {
        throw new SoftBotPyError("AUTH_INVALID", "telegram otp requires apiId and apiHash", "telegram");
      }
      let tgPkg: { TelegramClient: new (...args: unknown[]) => unknown; sessions: { StringSession: new (s: string) => unknown } };
      try {
        tgPkg = await (Function('return import("telegram")')() as Promise<typeof tgPkg>);
      } catch {
        throw new SoftBotPyError("AUTH_INVALID", "install optional peer 'telegram' (GramJS) for MTProto OTP", "telegram");
      }
      const sess = new tgPkg.sessions.StringSession(this.lastSession);
      const client = new tgPkg.TelegramClient(sess, this.opts.apiId, this.opts.apiHash, { connectionRetries: 3 }) as {
        start(opts: Record<string, unknown>): Promise<void>;
        disconnect(): Promise<void>;
        session: { save(): string };
      };
      this.tgClient = client;
      const cid = `tg_${randomBytes(8).toString("hex")}`;
      const challenge: AuthChallenge = { platform: "telegram", challengeId: cid, normalizedPhone: phone };
      this.challenges.set(cid, challenge);
      this.tgSignInTask = client.start({
        phoneNumber: async () => phone,
        phoneCode: () => new Promise<string>((res) => { this.tgResolveCode = res; }),
        password: () => new Promise<string>((res) => { this.tgResolvePassword = res; }),
        onError: (err: unknown) => { throw err; },
      });
      return challenge;
    }

    if (plat === "rubika") {
      const tmpAuth = makeTmpAuth();
      const secret = deriveRubikaSecret(tmpAuth);
      const res = await fetch(this.opts.baseUrl ?? RUBIKA_API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_version: "5",
          tmp_session: tmpAuth,
          data_enc: rubikaEncrypt(secret, {
            method: "sendCode",
            input: { phone_number: phone, send_type: "SMS" },
            client: RUBIKA_CLIENT_META,
          }),
        }),
      });
      const json = (await res.json()) as { data_enc?: string; data?: { phone_code_hash?: string } };
      const data = json.data_enc ? rubikaDecrypt(secret, json.data_enc) : json;
      const hash = String((data.data as { phone_code_hash?: string } | undefined)?.phone_code_hash ?? "");
      if (!hash) throw new SoftBotPyError("AUTH_INVALID", "rubika sendCode rejected", "rubika");
      const cid = `rb_${randomBytes(8).toString("hex")}`;
      const challenge: AuthChallenge = {
        platform: "rubika",
        challengeId: cid,
        normalizedPhone: phone,
        phoneCodeHash: hash,
        meta: { tmpAuth },
      };
      this.challenges.set(cid, challenge);
      return challenge;
    }

    const base = (this.opts.baseUrl ?? "https://tapi.bale.ai").replace(/\/+$/, "");
    const res = await fetch(`${base}/auth/sendCode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phone }),
    });
    const data = (await res.json()) as Record<string, unknown>;
    const cid = `bl_${randomBytes(8).toString("hex")}`;
    const challenge: AuthChallenge = {
      platform: "bale",
      challengeId: cid,
      normalizedPhone: phone,
      phoneCodeHash: String(data.phone_code_hash ?? data.transaction_hash ?? ""),
      meta: data,
    };
    this.challenges.set(cid, challenge);
    return challenge;
  }

  async signIn(params: {
    challengeId: string;
    code: string;
    password?: string;
    phone?: string;
  }): Promise<SessionHandle> {
    const clean = params.code.trim();
    if (!isValidOtp(clean)) {
      throw new SoftBotPyError("AUTH_INVALID", "otp code must be 4 to 8 digits", this.opts.platform);
    }
    const ch = this.challenges.get(params.challengeId);
    if (!ch) throw new SoftBotPyError("AUTH_INVALID", "unknown or expired challengeId", this.opts.platform);
    const phone = normalizePhone(params.phone ?? ch.normalizedPhone, ch.platform);

    if (ch.platform === "telegram") {
      if (!this.tgClient || !this.tgSignInTask || !this.tgResolveCode) {
        throw new SoftBotPyError("AUTH_INVALID", "call sendCode before signIn", "telegram");
      }
      this.tgResolveCode(clean);
      if (params.password && this.tgResolvePassword) this.tgResolvePassword(params.password);
      await this.tgSignInTask;
      this.challenges.delete(params.challengeId);
      return this.wrapHandle(this.tgClient.session.save(), { phone });
    }

    if (ch.platform === "rubika") {
      const tmpAuth = String(ch.meta?.tmpAuth ?? "");
      const secret = deriveRubikaSecret(tmpAuth);
      const res = await fetch(this.opts.baseUrl ?? RUBIKA_API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_version: "5",
          tmp_session: tmpAuth,
          data_enc: rubikaEncrypt(secret, {
            method: "signIn",
            input: { phone_number: phone, phone_code_hash: ch.phoneCodeHash, phone_code: clean },
            client: RUBIKA_CLIENT_META,
          }),
        }),
      });
      const json = (await res.json()) as { data_enc?: string; data?: Record<string, unknown> };
      const data = json.data_enc ? rubikaDecrypt(secret, json.data_enc) : json;
      const inner = (data.data as Record<string, unknown> | undefined) ?? {};
      const authKey = String(inner.auth ?? inner.auth_key ?? "");
      if (!authKey) throw new SoftBotPyError("AUTH_INVALID", "rubika signIn rejected", "rubika");
      const user = (inner.user as { user_guid?: string } | undefined) ?? {};
      this.challenges.delete(params.challengeId);
      return this.wrapHandle(JSON.stringify({ auth: authKey, phone, user_guid: user.user_guid ?? "" }), {
        userId: user.user_guid,
        phone,
      });
    }

    const base = (this.opts.baseUrl ?? "https://tapi.bale.ai").replace(/\/+$/, "");
    const res = await fetch(`${base}/auth/signIn`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone,
        phone_code_hash: ch.phoneCodeHash,
        code: clean,
        password: params.password,
      }),
    });
    const data = (await res.json()) as { session?: string; token?: string };
    const sess = data.session ?? data.token ?? "";
    if (!sess) throw new SoftBotPyError("AUTH_INVALID", "bale signIn returned empty session", "bale");
    this.challenges.delete(params.challengeId);
    return this.wrapHandle(sess, { phone });
  }
}
