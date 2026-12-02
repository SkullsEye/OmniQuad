// OmniQuad - Dual-Mode Wheel-Legged Quadruped
// Author: Umar Bin Muzzafar

import { EndpointConfig } from "./configTypes";

export const defaultEndpoints: EndpointConfig = {
  endpoints: [
    {
      description: "OmniQuad",
      address: "omniquad.local",
      port: 80,
    },
    {
      description: "Local Machine",
      address: "localhost",
      port: 80,
    },
    {
      description: "Remote Machine",
      address: "192.168.1.143",
      port: 80,
    },
  ],
  selection: 0,
};
