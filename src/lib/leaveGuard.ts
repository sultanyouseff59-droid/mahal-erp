/* A screen that would lose work asks first.
 *
 * The app's own tab strip and the back arrow live in the shell and navigate on their own; a page
 * cannot see those clicks. This tiny registry lets the screen register a guard while it holds
 * unsaved work, and lets the shell ask it before it navigates: the shell calls requestLeave() with
 * the navigation it is about to do, the screen shows its question and answers true when it took
 * over, and the shell does nothing until the screen calls proceed(). */
export type LeaveRequest = { proceed: () => void };

let handler: ((r: LeaveRequest) => boolean) | null = null;

export function setLeaveGuard(h: ((r: LeaveRequest) => boolean) | null): void {
  handler = h;
}

/** Ask the current screen before a navigation that would discard what it holds.
 *  Returns true when the screen took over (the caller must not navigate). */
export function requestLeave(proceed: () => void): boolean {
  if (!handler) return false;
  try { return handler({ proceed }); } catch { return false; }
}

/** The screen has taken its answer and is now leaving.
 *  While this is set the guard stands aside: the replayed click, the shell's back arrow and the
 *  popstate that follows must not open the question again over an already-cleared screen.
 *  Cleared after a moment in case the navigation never happens. */
export function beginLeave(skip: { current: boolean }, leaving: { current: boolean }): void {
  skip.current = true; leaving.current = true;
  setTimeout(() => { skip.current = false; leaving.current = false; }, 1500);
}
