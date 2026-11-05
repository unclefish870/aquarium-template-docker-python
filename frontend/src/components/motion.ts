// The app's motion with motion-v (STK-02), only for motion on the spring: an element that comes and goes moving
// (AnimatePresence with `exit`), or is pulled and springs back. A plain fade in and out is a Vue <Transition> in CSS,
// lifting and pressing are CSS of the modern layer (styles/_modern.scss) on the same spring as a curve (token
// `ease-spring`), lists move with AutoAnimate, a change of colour or opacity is a CSS transition. The app's frame sets MotionConfig to follow the device's reduced motion; then motion-v moves nothing
// (position, size and transforms jump to their end) and only fades. motion-v writes its styles through the CSSOM,
// which the CSP allows. Never `mode="popLayout"` of AnimatePresence or AnimateView: they add a <style> element (a
// structural test keeps them out).

/** The spring of every motion: quick, without overshooting far; `ease-spring` in ui.json is its curve for CSS. */
export const SPRING = { type: "spring", stiffness: 420, damping: 32, mass: 0.8 } as const;

/** How an element comes and goes: from below, faded. */
export const APPEAR = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: 8 },
} as const;
