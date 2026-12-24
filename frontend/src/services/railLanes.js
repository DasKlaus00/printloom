/* Zeilen für die Beschriftungen der Farm-Schiene: Module, die näher beieinander stehen
   als eine Beschriftung breit ist, kommen untereinander statt übereinander. */
export function railLanes(positions, minGap) {
  const last = []                       // zuletzt belegte Position je Zeile
  const order = positions.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0])
  const lanes = new Array(positions.length)
  for (const [p, i] of order) {
    let lane = last.findIndex(q => p - q >= minGap)
    if (lane < 0) lane = last.length
    last[lane] = p
    lanes[i] = lane
  }
  return lanes
}
