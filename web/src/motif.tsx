// The three original pen strokes repeat in the composer and lane headings.
export function Motif({ i }: { i: number }) {
  return (
    <svg
      width="48"
      height="36"
      viewBox="0 0 64 44"
      className={"motif ink" + i}
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      role="presentation"
    >
      {i === 0
        ? Array.from({ length: 4 }, (_, n) => (
            <path
              key={n}
              transform={"translate(0 " + (n * 5 - 8) + ")"}
              d="M3 26 Q12 10 24 21 T47 21 Q54 13 61 17"
            />
          ))
        : i === 1
          ? Array.from({ length: 6 }, (_, n) => (
              <ellipse
                key={n}
                cx="32"
                cy="22"
                rx="9"
                ry="20"
                transform={"rotate(" + n * 30 + " 32 22)"}
              />
            ))
          : Array.from({ length: 4 }, (_, n) => (
              <path
                key={n}
                transform={"translate(" + n * 10 + " 0)"}
                d="M8 7 L24 22 8 37"
              />
            ))}
    </svg>
  );
}
