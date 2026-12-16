"use client";

import { animate, motion, useInView, useReducedMotion } from "framer-motion";
import * as React from "react";

/** Card entrance: fade and rise once when scrolled into view (static if reduced motion). */
export function FadeUp({
  children,
  delay = 0,
  className,
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
}) {
  const reduce = useReducedMotion();
  if (reduce) return <div className={className}>{children}</div>;
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-40px" }}
      transition={{ duration: 0.45, delay, ease: "easeOut" }}
    >
      {children}
    </motion.div>
  );
}

/** Number that counts up when first visible. Screen readers get the final value. */
export function CountUp({
  value,
  format = (v) => Math.round(v).toLocaleString("en-GB"),
  className,
}: {
  value: number;
  format?: (v: number) => string;
  className?: string;
}) {
  const ref = React.useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduce = useReducedMotion();
  const [shown, setShown] = React.useState(reduce ? value : 0);

  React.useEffect(() => {
    if (reduce || !inView) {
      if (reduce) setShown(value);
      return;
    }
    const controls = animate(0, value, { duration: 1.1, ease: "easeOut", onUpdate: setShown });
    return () => controls.stop();
  }, [inView, reduce, value]);

  return (
    <span ref={ref} className={className}>
      <span aria-hidden>{format(shown)}</span>
      <span className="sr-only">{format(value)}</span>
    </span>
  );
}
