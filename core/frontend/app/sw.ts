/**
 * Service worker source for the opt-in PWA shell. Only built when the
 * frontend is built with SANE_PWA=1 (see next.config.ts); @serwist/next then
 * compiles it to public/sw.js. The caching rules (never /api, never pages or
 * anything sent with credentials) live in @tortu-ai/sane-ui/pwa/worker.
 */
import { installSaneServiceWorker, type SaneWorkerGlobal } from "@tortu-ai/sane-ui/pwa/worker";

declare const self: SaneWorkerGlobal;

installSaneServiceWorker({ precacheEntries: self.__SW_MANIFEST });
