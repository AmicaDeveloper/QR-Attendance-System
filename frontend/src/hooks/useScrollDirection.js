import { useEffect, useState } from "react";

/**
 * Tracks scroll direction on window.
 * Returns boolean: true (visible, translateY(0)) or false (hidden, translateY(100%))
 * Up-scroll: Bottom bar smoothly slides into view (translateY(0)).
 * Down-scroll: Bottom bar smoothly slides offscreen (translateY(100%)) to maximize readable screen real estate.
 * Maintain: Returns when near the top (scrollY < 30).
 */
export function useScrollDirection() {
  const [isVisible, setIsVisible] = useState(true);

  useEffect(() => {
    let lastScrollY = window.scrollY || 0;
    let ticking = false;

    const updateScrollDirection = () => {
      const scrollY = window.scrollY || 0;
      const diff = scrollY - lastScrollY;

      // Maintain: Returns when near the top (scrollY < 30)
      if (scrollY < 30) {
        setIsVisible(true);
      } else if (diff > 8) {
        // Down-scroll: Bottom bar smoothly slides offscreen (translateY(100%))
        setIsVisible(false);
      } else if (diff < -8) {
        // Up-scroll: Bottom bar smoothly slides into view (translateY(0))
        setIsVisible(true);
      }

      lastScrollY = scrollY > 0 ? scrollY : 0;
      ticking = false;
    };

    const onScroll = () => {
      if (!ticking) {
        window.requestAnimationFrame(updateScrollDirection);
        ticking = true;
      }
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return isVisible;
}
