import { useEffect, useState } from "react";

export default function useImagePreview(image) {
  const [preview, setPreview] = useState(null);
  useEffect(() => {
    if (!(image instanceof Blob)) return;
    const url = URL.createObjectURL(image);
    setPreview({ image, url });
    return () => URL.revokeObjectURL(url);
  }, [image]);

  return preview && preview.image === image ? preview.url : image?.url;
}
