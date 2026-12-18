/** Full-screen public pages: no site header or footer, the picture is the page. */
export default function ImmersiveLayout({ children }: LayoutProps<"/[locale]">) {
  return children;
}
