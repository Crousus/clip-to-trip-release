"use client"

import { LazyLoadImage, LazyLoadImageProps } from "react-lazy-load-image-component"
import "react-lazy-load-image-component/src/effects/opacity.css"

export const ShimmerPlaceholder = ({ className = "" }: { className?: string }) => (
  <div className={`w-full h-full shimmer-wrapper ${className}`}>
    <div className="shimmer"></div>
  </div>
)

const LazyImage = (props: LazyLoadImageProps) => {
  return <LazyLoadImage {...props} />
}

export default LazyImage






