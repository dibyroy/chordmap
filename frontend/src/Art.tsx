import { useId } from "react";
import { Song } from "./score";

const colors: Record<string, string[]> = {
  solar: [
    "#ffad61",
    "#ffe5ad",
    "#fff1bd",
    "#fa773f",
    "#d64622",
    "#982b22",
    "#492023",
    "#291a1d",
  ],
  fishin: [
    "#68acc3",
    "#f2d497",
    "#fff2c3",
    "#599daf",
    "#397992",
    "#21627a",
    "#10384e",
    "#092c3b",
  ],
  cedar: [
    "#889d83",
    "#ede1b6",
    "#fff4c9",
    "#899c72",
    "#5d795a",
    "#355544",
    "#1f372e",
    "#102522",
  ],
  afterglow: [
    "#674675",
    "#fba798",
    "#ffdaa3",
    "#ed6960",
    "#c75162",
    "#8d3759",
    "#49234b",
    "#2e1e38",
  ],
};
function Landscape({ name }: { name: string }) {
  const id = useId(),
    p = colors[name] || colors.solar,
    sea = name === "fishin";
  return (
    <svg className="land" viewBox="0 0 400 400" aria-hidden>
      <defs>
        <linearGradient id={id + "sky"} x2="0" y2="1">
          <stop stopColor={p[0]} />
          <stop offset=".57" stopColor={p[1]} />
        </linearGradient>
        <filter id={id + "grain"}>
          <feTurbulence
            type="fractalNoise"
            baseFrequency=".73"
            numOctaves="3"
            stitchTiles="stitch"
          />
          <feColorMatrix type="saturate" values="0" />
        </filter>
      </defs>
      <path fill={"url(#" + id + "sky)"} d="M0 0H400V400H0Z" />
      <circle
        cx={sea ? 255 : 196}
        cy={sea ? 155 : 147}
        r={sea ? 69 : 94}
        fill={p[2]}
      />
      <path
        fill={p[3]}
        d="M0 116 32 133 42 131 89 168 119 159 150 177 189 179 240 158 254 165 296 149 330 152 400 115V400H0Z"
      />
      <path
        fill={p[4]}
        d="M0 174 37 155 90 177 110 177 168 200 201 196 233 205 290 171 317 173 335 160 350 166 400 144V400H0Z"
      />
      <path
        fill={p[5]}
        d="M0 149 21 159 51 193 82 199 101 217 136 221 187 239 282 207 302 212 374 185 400 186V400H0Z"
      />
      <path fill={p[1]} d="M0 242H400V400H0Z" />
      {Array.from({ length: 65 }, (_, i) => (
        <path
          key={i}
          d={
            "M" +
            (Math.sin(i * 124) * 210 + 175) +
            " " +
            (i * 2.4 + 244) +
            "h" +
            (17 + i * 1.9)
          }
          stroke={p[3]}
          strokeWidth={1 + (i % 4)}
        />
      ))}
      <path
        fill={p[6]}
        d="M400 192 361 201 336 219 305 224 284 240 221 251 285 263 400 288ZM0 191 49 215 94 231 125 258 196 286 0 326Z"
      />
      <path
        fill={p[7]}
        d="M0 262Q75 271 145 326L198 335 282 305 400 251V400H0Z"
      />
      {!sea &&
        Array.from({ length: 120 }, (_, i) => {
          const x = (i * 83) % 400,
            h = 8 + (1 + Math.sin(i * 43)) * (Math.abs(x - 200) * 0.26 + 5),
            y = 363 - Math.abs(x - 200) * 0.45;
          return (
            <path
              key={i}
              transform={
                "translate(" + x + " " + y + ") scale(" + h / 100 + ")"
              }
              d="M0 -100 -7 -69 -4 -71 -12 -47 -7 -50 -17 -23 -11 -26 -21 0H21L11 -26 17 -23 7 -50 12 -47 4 -71 7 -69Z"
              fill={p[7]}
            />
          );
        })}
      {sea && (
        <path
          fill={p[7]}
          d="M191 267h68l-12 11h-45zm30-70v65h-36zm5 18 24 47h-24z"
        />
      )}
      <g fill={p[7]}>
        {[
          [76, 79, 1],
          [102, 63, 0.7],
          [123, 88, 0.55],
          [292, 100, 0.8],
          [314, 88, 0.5],
        ].map(([x, y, s]) => (
          <path
            key={x}
            transform={"translate(" + x + " " + y + ") scale(" + s + ")"}
            d="M-16 -6Q-5 -6 0 0 7 -7 17 -5 5 -3 0 5Q-6 -3 -16 -6"
          />
        ))}
      </g>
      <path
        fill="#fff"
        filter={"url(#" + id + "grain)"}
        opacity=".43"
        style={{ mixBlendMode: "multiply" }}
        d="M0 0H400V400H0Z"
      />
    </svg>
  );
}
export function Album({ song }: { song: Song }) {
  const name = song.sample || Object.keys(colors)[parseInt(song.id[0], 16) % 4];
  return song.artwork ? (
    <img className="cover" alt="" src={"/api/songs/" + song.id + "/cover"} />
  ) : (
    <span className="cover">
      <Landscape name={name} />
    </span>
  );
}
export function HeroArt() {
  return (
    <div className="art" aria-hidden>
      <svg className="waves" viewBox="0 0 760 360" preserveAspectRatio="none">
        {Array.from({ length: 33 }, (_, i) => (
          <path
            key={i}
            d={
              "M0 " +
              (180 + i * 2.8) +
              " C180 " +
              (180 + i * 2.8) +
              " 180 " +
              (330 - i * 5) +
              " 300 " +
              (246 - i * 4) +
              " S540 " +
              (315 + i * 3) +
              " 780 " +
              (50 + i * 4)
            }
            fill="none"
            stroke="currentColor"
            strokeWidth=".85"
          />
        ))}
      </svg>
      <div className="record">
        <div className="label">
          <div />
        </div>
      </div>
      <div className="sleeve">
        <Landscape name="solar" />
      </div>
    </div>
  );
}
