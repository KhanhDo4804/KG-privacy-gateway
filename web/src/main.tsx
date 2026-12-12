import { createRoot } from "react-dom/client";
import "@mantine/core/styles.css";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "./styles.css";
import Root from "./gateway/Root";
createRoot(document.getElementById("root")!).render(<Root />);
