const STORAGE_KEY = "andripa:seen-notices";
const RETENTION_DAYS = 60;
const RETENTION_MS = RETENTION_DAYS * 24 * 60 * 60 * 1000;

type SeenMap = Record<string, number>;

function readPruned(now: number): SeenMap {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) return {};

  const parsed: unknown = JSON.parse(raw);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};

  const fresh: SeenMap = {};
  for (const [id, seenAt] of Object.entries(parsed)) {
    if (typeof seenAt === "number" && Number.isFinite(seenAt) && now - seenAt <= RETENTION_MS) {
      fresh[id] = seenAt;
    }
  }
  return fresh;
}

/** Carrega os IDs de avisos vistos nos últimos 60 dias. */
export function loadSeenNotices(): Set<string> {
  try {
    return new Set(Object.keys(readPruned(Date.now())));
  } catch {
    return new Set();
  }
}

/** Marca uma lista de IDs como vistos agora e descarta registros com mais de 60 dias. */
export function markNoticesSeen(ids: Iterable<string>): void {
  try {
    const now = Date.now();
    const current = readPruned(now);
    for (const id of ids) {
      current[id] = now;
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(current));
  } catch {
    /* modo privado ou cota excedida: ignora sem quebrar a tela */
  }
}