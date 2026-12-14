/**
 * Dialogs and sheets must not close because a menu, select or popover that
 * was opened from inside them is being dismissed by the same click.
 *
 * The page records, before anything else handles a press, whether such a
 * popup was showing. That covers touch and pen as well as the mouse: for
 * those the dialog only hears about the press on the later click, when the
 * popup has already gone from the page.
 */
const POPUP = '[role="menu"], [role="listbox"], [data-slot="popover-content"]';
const WINDOW_MS = 800;

let pressedWithPopupAt = 0;

if (typeof document !== "undefined") {
  document.addEventListener(
    "pointerdown",
    () => {
      if (document.querySelector(POPUP)) pressedWithPopupAt = Date.now();
    },
    true,
  );
}

/** True when the press being handled began while a popup was open. */
export function pressBeganOnPopup(): boolean {
  return Date.now() - pressedWithPopupAt < WINDOW_MS || document.querySelector(POPUP) !== null;
}
