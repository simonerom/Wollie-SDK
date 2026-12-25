const {days} = await api.read("forecast", {station: api.input.station});
if (api.tool === "rain_check") {
  const count = days.slice(0, 7).filter(day => day.rain).length;
  return {notify: count > 0, value: count};
}
if (api.tool === "outlook") {
  const count = Math.max(0, Math.min(7, api.input.days));
  return {days: days.slice(0, count).filter(row =>
    row.high >= api.input.min_high && (!api.input.wet_only || row.rain))};
}
return {days: days.slice(0, 7)};
