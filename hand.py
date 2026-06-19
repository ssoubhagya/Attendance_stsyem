import cv2
import mediapipe as mp


mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils
TIP_IDS = [4, 8, 12, 16, 20]


def count_fingers(lm_list):
    finger_count = 0

    if lm_list[TIP_IDS[0]][0] > lm_list[TIP_IDS[0] - 1][0]:
        finger_count += 1

    for i in range(1, 5):
        if lm_list[TIP_IDS[i]][1] < lm_list[TIP_IDS[i] - 2][1]:
            finger_count += 1

    return finger_count


def main():
    hands = mp_hands.Hands(
        static_image_mode=False,
        max_num_hands=3,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.7,
    )

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam. Check camera permission or camera index.")

    try:
        while True:
            success, frame = cap.read()
            if not success:
                print("Could not read frame from webcam.")
                break

            frame = cv2.flip(frame, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)
            total_fingers = 0

            if result.multi_hand_landmarks:
                for hand_landmarks in result.multi_hand_landmarks:
                    h, w, _ = frame.shape
                    lm_list = []

                    for lm in hand_landmarks.landmark:
                        cx = int(lm.x * w)
                        cy = int(lm.y * h)
                        lm_list.append((cx, cy))

                    total_fingers += count_fingers(lm_list)
                    mp_drawing.draw_landmarks(
                        frame,
                        hand_landmarks,
                        mp_hands.HAND_CONNECTIONS,
                    )

            cv2.rectangle(frame, (20, 20), (240, 120), (0, 255, 0), -1)
            cv2.putText(
                frame,
                f"Fingers: {total_fingers}",
                (35, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (255, 225, 25),
                2,
            )

            cv2.imshow("Finger Counter", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        hands.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
