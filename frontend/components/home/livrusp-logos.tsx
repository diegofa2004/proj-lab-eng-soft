import Image from "next/image";

type LivruspLogoProps = {
  alt?: string;
  className?: string;
};

export function LivruspLogo({ alt = "LivrUSP", className }: LivruspLogoProps) {
  return (
    <Image
      alt={alt}
      className={className}
      height={243}
      src="/livrusp-logo.svg"
      unoptimized
      width={1103}
    />
  );
}

export function LivruspHeaderLogo() {
  return <LivruspLogo className="block h-auto w-36 sm:w-[170px] lg:w-32 2xl:w-[170px]" />;
}

export function LivruspFooterLogo() {
  return <LivruspLogo className="block h-auto w-[min(100%,220px)] sm:w-[290px] sm:max-w-full" />;
}
