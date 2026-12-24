// What a failed request means and what the page tells the visitor. No DOM and no
// imports, so a test can call it.

/** A request that did not succeed; `kind` is what `failureKind` made of it. */
export class Failure extends Error {
  constructor(kind) {
    super(kind);
    this.kind = kind;
  }
}

/**
 * "la 1:00": the hour Cloudflare's free day starts again (00:00 UTC) on the visitor's own clock.
 * `now` and `timeZone` are only there for tests.
 */
export function backAt(now = new Date(), timeZone = undefined) {
  const next = new Date(now);
  next.setUTCHours(24, 0, 0, 0);
  const hour = next.toLocaleTimeString("es-ES", { hour: "numeric", minute: "2-digit", timeZone });
  return `${hour.startsWith("1:") ? "la" : "las"} ${hour}`;
}

/**
 * "quota", "offline" or "server" for an answer's status (null when none came).
 * The Worker never answers 429 itself: it is Cloudflare refusing, the day's free requests being spent.
 */
export function failureKind(status) {
  if (status == null) return "offline";
  return status === 429 ? "quota" : "server";
}

const TOO_MANY = "Hoy ha entrado tanta gente a la lista que";

/** The sentence for what failed (`list`, `claims`, `save`) and how, in the page's voice. */
export function messageFor(what, kind, { now, timeZone } = {}) {
  const back = () => backAt(now, timeZone);
  const offline = kind === "offline";
  switch (what) {
    case "list":
      if (kind === "quota") return `${TOO_MANY} ya no puede abrirse. Vuelve a entrar a partir de ${back()}.`;
      return offline
        ? "No se puede abrir la lista: parece que no hay conexión a internet."
        : "La lista no responde ahora mismo. Prueba otra vez en un momento.";
    case "claims":
      if (kind === "quota") {
        return `${TOO_MANY} no se puede saber qué regalos están ya reservados, así que no se puede reservar ninguno. Vuelve a entrar a partir de ${back()}.`;
      }
      return offline
        ? "No se ha podido saber qué regalos están ya reservados: parece que no hay conexión a internet. Mientras tanto no se puede reservar ninguno."
        : "No se ha podido saber qué regalos están ya reservados. Mientras tanto no se puede reservar ninguno.";
    default:
      if (kind === "quota") return `No se ha guardado nada. ${TOO_MANY} ya no puede guardar más cambios. Vuelve a probar a partir de ${back()}.`;
      return offline
        ? "No se ha guardado: parece que no hay conexión a internet. Prueba otra vez."
        : "No se ha guardado. Prueba otra vez en un momento.";
  }
}

/**
 * What the Worker's own refusal of a change means: its sentence, and whether the list
 * itself is out of date and has to be read again, not only who has what.
 */
export function refusal(error) {
  switch (error) {
    case "taken":
      return { message: "Alguien acaba de reservarlo. La lista ya está al día.", reload: false };
    case "not-yours":
      return {
        message: "Esa reserva se hizo desde otro móvil u ordenador, así que solo se puede cambiar desde allí.",
        reload: false,
      };
    case "gift":
      return { message: "Ese regalo ya no está en la lista.", reload: true };
    default:
      return { message: messageFor("save", "server"), reload: false };
  }
}

/** A button to try again only helps when what failed may work a moment later. */
export const canRetry = (what, kind) => what !== "save" && kind !== "quota";
