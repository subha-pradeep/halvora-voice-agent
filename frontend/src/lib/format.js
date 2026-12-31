// 12500 -> "₹12,500", with Indian digit grouping
export function rupees(amount) {
  return `₹${amount.toLocaleString("en-IN")}`
}

// "12-20" -> "20 December"
export function monthDay(value) {
  const [month, day] = value.split("-").map(Number)
  return new Date(2000, month - 1, day).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
  })
}

// "14:00" -> "2 pm"
export function clockTime(value) {
  const [hours, minutes] = value.split(":").map(Number)
  const suffix = hours < 12 ? "am" : "pm"
  const hour = hours % 12 || 12
  return minutes ? `${hour}:${String(minutes).padStart(2, "0")} ${suffix}` : `${hour} ${suffix}`
}

export function lowestPrice(hotel) {
  return Math.min(...hotel.rooms.map((room) => room.base_price))
}

// ["Daily yoga", "Boat ride"] -> "Daily yoga, boat ride"
export function sentence(items) {
  const [first, ...rest] = items
  return [first, ...rest.map((item) => item[0].toLowerCase() + item.slice(1))].join(", ")
}

// 1350 -> "1.35 s"
export function seconds(ms) {
  return ms == null ? "–" : `${(ms / 1000).toFixed(2)} s`
}
