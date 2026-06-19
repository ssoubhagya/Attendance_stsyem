import ctypes

import cv2
import mediapipe as mp


mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils

INDEX_TIP = 8
INDEX_PIP = 6
FRAME_REDUCTION = 80
SMOOTHING = 7

user32 = ctypes.windll.user32
SCREEN_WIDTH = user32.GetSystemMetrics(0)
SCREEN_HEIGHT = user32.GetSystemMetrics(1)


def get_landmark_points(hand_landmarks, frame_width, frame_height):
    points = []
    for lm in hand_landmarks.landmark:
        points.append((int(lm.x * frame_width), int(lm.y * frame_height)))
    return points


def index_finger_is_up(points):
    return points[INDEX_TIP][1] < points[INDEX_PIP][1]


def move_mouse_from_index(points, frame_width, frame_height, previous_x, previous_y):
    index_x, index_y = points[INDEX_TIP]

    target_x = int(
        (index_x - FRAME_REDUCTION)
        * SCREEN_WIDTH
        / (frame_width - (FRAME_REDUCTION * 2))
    )
    target_y = int(
        (index_y - FRAME_REDUCTION)
        * SCREEN_HEIGHT
        / (frame_height - (FRAME_REDUCTION * 2))
    )

    target_x = max(0, min(SCREEN_WIDTH - 1, target_x))
    target_y = max(0, min(SCREEN_HEIGHT - 1, target_y))

    current_x = previous_x + (target_x - previous_x) / SMOOTHING
    current_y = previous_y + (target_y - previous_y) / SMOOTHING

    user32.SetCursorPos(int(current_x), int(current_y))
    return current_x, current_y


def main():
    hands = mp_hands.Hands(
        static_image_mode=False,
        max_num_hands=1,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.7,
    )

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam. Check camera permission or camera index.")

    previous_x = SCREEN_WIDTH / 2
    previous_y = SCREEN_HEIGHT / 2

    try:
        while True:
            success, frame = cap.read()
            if not success:
                print("Could not read frame from webcam.")
                break

            frame = cv2.flip(frame, 1)
            frame_height, frame_width, _ = frame.shape
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)
            status = "Raise index finger to move mouse"
            active = False

            cv2.rectangle(
                frame,
                (FRAME_REDUCTION, FRAME_REDUCTION),
                (frame_width - FRAME_REDUCTION, frame_height - FRAME_REDUCTION),
                (255, 0, 255),
                2,
            )

            if result.multi_hand_landmarks:
                hand_landmarks = result.multi_hand_landmarks[0]
                points = get_landmark_points(hand_landmarks, frame_width, frame_height)
                active = index_finger_is_up(points)

                if active:
                    previous_x, previous_y = move_mouse_from_index(
                        points,
                        frame_width,
                        frame_height,
                        previous_x,
                        previous_y,
                    )
                    status = "Mouse active"

                mp_drawing.draw_landmarks(
                    frame,
                    hand_landmarks,
                    mp_hands.HAND_CONNECTIONS,
                )

            box_color = (0, 180, 0) if active else (0, 0, 255)
            cv2.rectangle(frame, (20, 20), (380, 85), box_color, -1)
            cv2.putText(
                frame,
                status,
                (35, 62),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
            )

            cv2.imshow("Index Finger Mouse", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        hands.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
