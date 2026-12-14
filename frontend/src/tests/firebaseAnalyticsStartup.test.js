const mockFirebaseApp = {};
const mockAnalytics = jest.fn();
const mockInitialize = jest.fn(() => mockFirebaseApp);

jest.mock("firebase/app", () => ({
  analytics: mockAnalytics,
  initializeApp: mockInitialize,
}));
jest.mock("firebase/auth", () => ({}));
jest.mock("firebase/analytics", () => ({}));

test("Firebase Auth initializes immediately and Analytics waits for connectivity", async () => {
  const onLine = jest.spyOn(window.navigator, "onLine", "get");
  const supported = jest.fn().mockResolvedValue(true);
  mockInitialize.mockReturnValue(mockFirebaseApp);
  mockAnalytics.isSupported = supported;
  onLine.mockReturnValue(false);
  try {
    const { default: firebaseApp } = require("utils/fireauth");
    expect(firebaseApp).toBe(mockFirebaseApp);
    expect(mockInitialize).toHaveBeenCalledTimes(1);
    expect(supported).not.toHaveBeenCalled();
    expect(mockAnalytics).not.toHaveBeenCalled();

    onLine.mockReturnValue(true);
    window.dispatchEvent(new Event("online"));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(supported).toHaveBeenCalledTimes(1);
    expect(mockAnalytics).toHaveBeenCalledTimes(1);
    expect(mockInitialize).toHaveBeenCalledTimes(1);
  } finally {
    onLine.mockRestore();
  }
});
