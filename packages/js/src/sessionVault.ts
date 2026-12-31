import { createCipheriv, createDecipheriv, createHash, randomBytes } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { SoftBotPyError } from "./errors.js";

export class SessionVault {
  private readonly key: Buffer;

  constructor(secret: string) {
    this.key = createHash("sha256").update(secret, "utf8").digest();
  }

  static fromEnv(envVar = "SOFTBOTPY_SESSION_KEY"): SessionVault {
    const secret = process.env[envVar];
    if (!secret) throw new SoftBotPyError("AUTH_INVALID", `${envVar} is not set`, "core");
    return new SessionVault(secret);
  }

  seal(plaintext: string): string {
    const iv = randomBytes(12);
    const cipher = createCipheriv("aes-256-gcm", this.key, iv);
    const ct = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);
    const tag = cipher.getAuthTag();
    return Buffer.concat([iv, tag, ct]).toString("base64url");
  }

  open(sealed: string): string {
    const blob = Buffer.from(sealed, "base64url");
    const iv = blob.subarray(0, 12);
    const tag = blob.subarray(12, 28);
    const ct = blob.subarray(28);
    const decipher = createDecipheriv("aes-256-gcm", this.key, iv);
    decipher.setAuthTag(tag);
    return Buffer.concat([decipher.update(ct), decipher.final()]).toString("utf8");
  }

  saveFile(filePath: string, plaintext: string): void {
    mkdirSync(dirname(filePath), { recursive: true });
    writeFileSync(filePath, this.seal(plaintext), { encoding: "utf8", mode: 0o600 });
  }

  loadFile(filePath: string): string {
    return this.open(readFileSync(filePath, "utf8").trim());
  }
}
