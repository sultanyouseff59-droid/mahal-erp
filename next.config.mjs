import path from "node:path";

/** @type {import('next').NextConfig} */
export default { output: "standalone", poweredByHeader: false, reactStrictMode: true,
  // البيلد بيفشل لو فيه اسم مش متعرّف أو خطأ نوع: ٤ شاشات وصلت لصاحب المعرض بترمي error boundary
  // لأن الفحصين دول كانوا متعطّلين. مفيش تسليم من غير tsc نضيف.
  experimental: { cpus: 2 },
  // المسار @/… بيشاور على src — بنثبّته هنا كمان عشان ما يعتمدش على قراءة tsconfig وقت البناء
  webpack: (config) => {
    config.resolve.alias = { ...(config.resolve.alias || {}), "@": path.resolve(process.cwd(), "src") };
    return config;
  } };
