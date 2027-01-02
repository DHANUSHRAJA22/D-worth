/**
 * Central mapping between Indian banks / card variants and local SVG assets
 * stored in /public/images/cards/. Never relies on external image URLs.
 */

export interface BankPreset {
  name: string;
  slug: string;
  defaultImage: string;
  variants?: Record<string, string>;
  theme: string;
}

export const BANK_PRESETS: BankPreset[] = [
  {
    name: "HDFC Bank",
    slug: "hdfc",
    defaultImage: "/images/cards/hdfc/default.svg",
    variants: {
      millennia: "/images/cards/hdfc/millennia.svg",
      millenia: "/images/cards/hdfc/millennia.svg",
    },
    theme: "navy",
  },
  {
    name: "ICICI Bank",
    slug: "icici",
    defaultImage: "/images/cards/icici/default.svg",
    theme: "crimson",
  },
  {
    name: "SBI Card",
    slug: "sbi",
    defaultImage: "/images/cards/sbi/default.svg",
    theme: "blue",
  },
  {
    name: "Axis Bank",
    slug: "axis",
    defaultImage: "/images/cards/axis/default.svg",
    theme: "violet",
  },
  {
    name: "Kotak Mahindra Bank",
    slug: "kotak",
    defaultImage: "/images/cards/kotak/default.svg",
    theme: "crimson",
  },
  {
    name: "IDFC FIRST Bank",
    slug: "idfc",
    defaultImage: "/images/cards/idfc/default.svg",
    theme: "crimson",
  },
  {
    name: "IndusInd Bank",
    slug: "indusind",
    defaultImage: "/images/cards/indusind/default.svg",
    theme: "amber",
  },
  {
    name: "Federal Bank",
    slug: "federal",
    defaultImage: "/images/cards/federal/default.svg",
    theme: "blue",
  },
  {
    name: "Yes Bank",
    slug: "yesbank",
    defaultImage: "/images/cards/yesbank/default.svg",
    theme: "blue",
  },
  {
    name: "AU Small Finance Bank",
    slug: "au",
    defaultImage: "/images/cards/au/default.svg",
    theme: "violet",
  },
  {
    name: "HSBC",
    slug: "hsbc",
    defaultImage: "/images/cards/hsbc/default.svg",
    theme: "slate",
  },
  {
    name: "RBL Bank",
    slug: "rbl",
    defaultImage: "/images/cards/rbl/default.svg",
    theme: "navy",
  },
  {
    name: "American Express",
    slug: "amex",
    defaultImage: "/images/cards/amex/default.svg",
    theme: "emerald",
  },
  {
    name: "OneCard",
    slug: "onecard",
    defaultImage: "/images/cards/onecard/default.svg",
    theme: "slate",
  },
  {
    name: "Slice",
    slug: "slice",
    defaultImage: "/images/cards/slice/default.svg",
    theme: "violet",
  },
];

export const FALLBACK_CARD_IMAGE = "/images/cards/fallback/default.svg";

export const OFFER_CATEGORIES = [
  "Online Shopping",
  "Food Delivery",
  "Dining",
  "Travel",
  "Flights",
  "Hotels",
  "Fuel",
  "Movies",
  "Entertainment",
  "Electronics",
  "Grocery",
  "Recharge & Bills",
  "Cashback",
  "Airport Lounge",
  "Railway Lounge",
  "Reward Points",
  "Other",
] as const;

export function resolveCardImage(
  bankName: string,
  cardName?: string,
  explicitPath?: string | null,
): string {
  if (explicitPath && explicitPath.startsWith("/images/cards/")) {
    return explicitPath;
  }
  const bankKey = bankName.trim().toLowerCase();
  const variantKey = (cardName ?? "").trim().toLowerCase();
  const preset = BANK_PRESETS.find(
    (b) =>
      bankKey.includes(b.slug) ||
      bankKey.includes(b.name.toLowerCase()) ||
      b.name.toLowerCase().includes(bankKey),
  );
  if (!preset) return FALLBACK_CARD_IMAGE;
  if (preset.variants && variantKey) {
    for (const [k, path] of Object.entries(preset.variants)) {
      if (variantKey.includes(k)) return path;
    }
  }
  return preset.defaultImage;
}

export function networkLabel(network: string): string {
  switch (network) {
    case "visa":
      return "Visa";
    case "mastercard":
      return "Mastercard";
    case "rupay":
      return "RuPay";
    case "amex":
      return "Amex";
    default:
      return "Other";
  }
}

export function formatInrAmount(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (Number.isNaN(num)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatTierLabel(tier: string | null | undefined): string {
  if (!tier) return "";
  const map: Record<string, string> = {
    ENTRY: "Entry",
    MID: "Mid-tier",
    PREMIUM: "Premium",
    SUPER_PREMIUM: "Super premium",
    INVITE_ONLY: "Invite only",
  };
  const key = tier.trim().toUpperCase();
  return map[key] ?? tier.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
}

/** Avoid redundant prefixes like "HDFC Bank HDFC Millennia Credit Card". */
export function formatCardTitle(bankName: string, cardName: string): string {
  const b = bankName.trim();
  const c = cardName.trim();
  const firstWord = b.split(/\s+/)[0]?.toLowerCase() ?? "";
  if (firstWord && c.toLowerCase().includes(firstWord)) {
    return c;
  }
  return `${b} ${c}`;
}

export function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return `${count} ${count === 1 ? singular : plural}`;
}
