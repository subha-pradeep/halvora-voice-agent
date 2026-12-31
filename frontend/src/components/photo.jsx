import { PHOTOS } from "@/photos"
import { cn } from "@/lib/utils"

// `sizes` tells the browser how wide the photo is shown, so that phones
// can download the smaller file.
export function Photo({ name, sizes = "100vw", eager = false, className }) {
  return (
    <img
      src={`/photos/${name}-1600.jpg`}
      srcSet={`/photos/${name}-800.jpg 800w, /photos/${name}-1600.jpg 1600w`}
      sizes={sizes}
      alt={PHOTOS[name].alt}
      loading={eager ? "eager" : "lazy"}
      fetchPriority={eager ? "high" : "auto"}
      className={cn("w-full bg-secondary object-cover", className)}
    />
  )
}
