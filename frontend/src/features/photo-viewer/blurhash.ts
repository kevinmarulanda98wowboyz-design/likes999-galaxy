const DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#$%*+,-.:;=?@[]^_{|}~";

function decode83(value: string): number {
  let result = 0;
  for (const char of value) {
    const digit = DIGITS.indexOf(char);
    if (digit < 0) throw new Error("blurhash: carácter inválido");
    result = result * 83 + digit;
  }
  return result;
}

function sRGBToLinear(value: number): number {
  const channel = value / 255;
  return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
}

function linearToSRGB(value: number): number {
  const channel = Math.max(0, Math.min(1, value));
  return channel <= 0.0031308
    ? Math.round(channel * 12.92 * 255)
    : Math.round((1.055 * channel ** (1 / 2.4) - 0.055) * 255);
}

const signPow = (value: number, exponent: number) =>
  Math.sign(value) * Math.abs(value) ** exponent;

export function blurhashToDataUrl(hash: string, width = 32, height = 32): string {
  if (!hash || hash.length < 6 || typeof document === "undefined") return "";
  try {
    const sizeFlag = decode83(hash[0]);
    const numY = Math.floor(sizeFlag / 9) + 1;
    const numX = (sizeFlag % 9) + 1;
    if (hash.length < 6 + 2 * (numX * numY - 1)) return "";
    const maximumValue = (decode83(hash[1]) + 1) / 166;
    const colors: Array<[number, number, number]> = [];
    const dc = decode83(hash.slice(2, 6));
    colors.push([
      sRGBToLinear(dc >> 16),
      sRGBToLinear((dc >> 8) & 255),
      sRGBToLinear(dc & 255)
    ]);
    for (let index = 1; index < numX * numY; index += 1) {
      const value = decode83(hash.slice(4 + index * 2, 6 + index * 2));
      const quantR = Math.floor(value / (19 * 19));
      const quantG = Math.floor(value / 19) % 19;
      const quantB = value % 19;
      colors.push([
        signPow((quantR - 9) / 9, 2) * maximumValue,
        signPow((quantG - 9) / 9, 2) * maximumValue,
        signPow((quantB - 9) / 9, 2) * maximumValue
      ]);
    }
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) return "";
    const image = context.createImageData(width, height);
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        let r = 0;
        let g = 0;
        let b = 0;
        for (let j = 0; j < numY; j += 1) {
          for (let i = 0; i < numX; i += 1) {
            const basis =
              Math.cos((Math.PI * x * i) / width) * Math.cos((Math.PI * y * j) / height);
            const [cr, cg, cb] = colors[i + j * numX];
            r += cr * basis;
            g += cg * basis;
            b += cb * basis;
          }
        }
        const offset = 4 * (x + y * width);
        image.data[offset] = linearToSRGB(r);
        image.data[offset + 1] = linearToSRGB(g);
        image.data[offset + 2] = linearToSRGB(b);
        image.data[offset + 3] = 255;
      }
    }
    context.putImageData(image, 0, 0);
    return canvas.toDataURL();
  } catch {
    return "";
  }
}

function encode83(value: number, length: number): string {
  let remaining = Math.max(0, Math.floor(value));
  let result = "";
  for (let index = 0; index < length; index += 1) {
    result = DIGITS[remaining % 83] + result;
    remaining = Math.floor(remaining / 83);
  }
  return result;
}

export function encodeBlurhash(
  data: Uint8ClampedArray,
  width: number,
  height: number,
  componentsX = 4,
  componentsY = 3
): string {
  if (!width || !height || data.length < width * height * 4) return "";
  const linear = new Float32Array(width * height * 3);
  for (let pixel = 0; pixel < width * height; pixel += 1) {
    const offset = pixel * 4;
    linear[pixel * 3] = sRGBToLinear(data[offset]);
    linear[pixel * 3 + 1] = sRGBToLinear(data[offset + 1]);
    linear[pixel * 3 + 2] = sRGBToLinear(data[offset + 2]);
  }

  const factors: Array<[number, number, number]> = [];
  for (let j = 0; j < componentsY; j += 1) {
    for (let i = 0; i < componentsX; i += 1) {
      let r = 0;
      let g = 0;
      let b = 0;
      for (let y = 0; y < height; y += 1) {
        const basisY = Math.cos((Math.PI * j * y) / height);
        for (let x = 0; x < width; x += 1) {
          const basis = Math.cos((Math.PI * i * x) / width) * basisY;
          const offset = (x + y * width) * 3;
          r += basis * linear[offset];
          g += basis * linear[offset + 1];
          b += basis * linear[offset + 2];
        }
      }
      const normalisation = i === 0 && j === 0 ? 1 : 2;
      const scale = normalisation / (width * height);
      factors.push([r * scale, g * scale, b * scale]);
    }
  }

  const [dcR, dcG, dcB] = factors[0];
  const dc = (linearToSRGB(dcR) << 16) | (linearToSRGB(dcG) << 8) | linearToSRGB(dcB);

  let maximumValue = 0;
  for (let index = 1; index < factors.length; index += 1) {
    const [r, g, b] = factors[index];
    maximumValue = Math.max(maximumValue, Math.abs(r), Math.abs(g), Math.abs(b));
  }
  const quantisedMaximumValue = Math.max(0, Math.min(82, Math.floor(maximumValue * 166)));
  const acScale = (quantisedMaximumValue + 1) / 166;
  let ac = "";
  for (let index = 1; index < factors.length; index += 1) {
    const [r, g, b] = factors[index];
    const quantR = Math.floor(
      Math.max(0, Math.min(18, Math.floor(signPow(r / acScale, 0.5) * 9 + 9.5)))
    );
    const quantG = Math.floor(
      Math.max(0, Math.min(18, Math.floor(signPow(g / acScale, 0.5) * 9 + 9.5)))
    );
    const quantB = Math.floor(
      Math.max(0, Math.min(18, Math.floor(signPow(b / acScale, 0.5) * 9 + 9.5)))
    );
    ac += encode83(quantR * 19 * 19 + quantG * 19 + quantB, 2);
  }

  const sizeFlag = componentsX - 1 + (componentsY - 1) * 9;
  return (
    encode83(sizeFlag, 1) +
    encode83(quantisedMaximumValue, 1) +
    encode83(dc, 4) +
    ac
  );
}

export async function blurhashFromFile(file: File): Promise<string> {
  if (typeof document === "undefined") return "";
  const objectUrl = URL.createObjectURL(file);
  try {
    const image = await new Promise<HTMLImageElement>((resolve, reject) => {
      const element = new Image();
      element.onload = () => resolve(element);
      element.onerror = () => reject(new Error("No se pudo leer la imagen."));
      element.src = objectUrl;
    });
    const width = 32;
    const height = 32;
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) return "";
    context.drawImage(image, 0, 0, width, height);
    return encodeBlurhash(context.getImageData(0, 0, width, height).data, width, height);
  } catch {
    return "";
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}
