import { useLayoutEffect, useRef } from "react";

// Underline follows the selected control at its actual rendered width. Its
// natural resting position also works with animation disabled.
export function Indicator({ selected }: { selected: string | number }) {
  const mark = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const node = mark.current!,
      bar = node.parentElement!;
    function measure() {
      const target = bar.querySelector<HTMLElement>('[aria-pressed="true"]');
      if (!target) return;
      node.style.width = target.offsetWidth + "px";
      node.style.translate = target.offsetLeft + "px";
    }
    measure();
    const resize = new ResizeObserver(measure);
    resize.observe(bar);
    for (const control of bar.querySelectorAll("button"))
      resize.observe(control);
    return () => resize.disconnect();
  }, [selected]);
  return <span ref={mark} className="underline" aria-hidden />;
}
