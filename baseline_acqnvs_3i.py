from pathlib import Path
from datetime import datetime
from contextlib import contextmanager

from wait_on_task_3i import *
from rois.obtain_strc_mask_from_mask import obtain_strc_mask_from_mask
from params.play_tone import play_tone
from recording_acqnvs_3i import recording_acqnvs_3i
from rois.obtain_roi import get_roi

def baseline_acqnvs_3i_old(task_set, path_data, roi_mask):
    # Save path
    base_name = 'baseline_online'
    dilation_factor = 1 # 2
    task_set['cb']['baseline_frames'] = int(np.ceil(task_set['cb']['baseline_len'] * task_set['im']['frame_rate'] * dilation_factor))

    bdata_path = path_data['save_path'] / f'{base_name}_{datetime.now().strftime("%y%m%dt%H%M%S")}.npy'

    save_path_expt = path_data['save_path'] / 'im' / 'baseline'
    if task_set['save']:
        save_path_expt.mkdir(parents=True, exist_ok=True)

    print(f'Baseline recording will consist of {task_set["cb"]["baseline_frames"]} frames')

    if task_set['expt']['bg']['load']:
        try:
            matches = [path for path in path_data['save_path'].rglob('*') if base_name in path.name]
            base_activity = np.load(matches[-1], allow_pickle=True)
            print(f'Loading {matches[-1].name}...')
        except FileNotFoundError:
            print('Baseline data not found. Please run baseline_acqnvs_3i.')
            exit(1)
        return base_activity, task_set

    # Creates an instance of slidebook reader
    sb_file_reader, task_set['cb']['baseline_capture'] = wait_for_reader_with_latest_capture(path_data['sldy_path'])
    task_set = get_recording_settings(sb_file_reader, task_set['roi']['capture'], task_set)

    # Initialize baseline variables
    number_neurons = int(np.max(roi_mask))
    strc_mask = obtain_strc_mask_from_mask(roi_mask)
    base_activity = np.full((number_neurons, task_set['cb']['baseline_frames']), np.nan)
    base_activity, task_set = recording_acqnvs_3i(base_activity, task_set['cb']['baseline_frames'], task_set, sb_file_reader, bdata_path, task_set['cb']['baseline_capture'], {'type': 'baseline', 'strc_mask': strc_mask})

    print('Finished baseline acquisition')
    play_tone(7000, 1)
    return base_activity, task_set


def baseline_acqnvs_3i(task_set, path_data, roi_mask):
    frame_limit = int(np.ceil(task_set['im']['fs'] * task_set['im']['time_sec']))
    roi_channel = task_set['im']['roi_channel']
    roi_channel_name = task_set['im']['roi_channel_name']
    stream_name = f'baseline_online_{roi_channel_name}_stream'

    save = task_set['im']['save']
    frame_counter = 0

    print('STARTING RECORDING!!!')
    capture = -1

    try:
        # Assures that the streaming has started and that the first frame has been captured
        for attempt in range(500):
            if capture == -1:
                print('Finding Capture...')
                sb_reader = SBReadFile()
                sb_reader.Open(str(path_data['sldy_path']), All=False)
                capture = sb_reader.GetNumCaptures() - 1
            elif capture == -1 and attempt == 499:
                raise RuntimeError("No captures found in SlideBook file.")
            else:
                break

        # Assures that the red channel is present in the capture
        channel_count = sb_reader.GetNumChannels(capture)
        channel_names = [
            sb_reader.GetChannelName(capture, channel_index)
            for channel_index in range(channel_count)
        ]
        if roi_channel not in channel_names:
            raise RuntimeError(
                f"'{roi_channel}' not found in SlideBook capture; "
                f"Available channels: {channel_names}"
            )

        # Creates a list of numpy arrays to store the image data for each channel
        rows = sb_reader.GetNumYRows(capture)
        cols = sb_reader.GetNumXColumns(capture)
        image_data = np.empty((frame_limit, rows, cols), np.uint16)
        baseline_data = np.empty((int(np.max(roi_mask)), frame_limit, rows, cols), np.uint16) # review this line, it may be wrong

        temp_tp = 0
        # Assures that the number of frames captured matches the expected number of frames
        while temp_tp <= frame_limit:
            latest_tp = sb_reader.GetNumTimepoints(capture)

            # Captures have to be sequential
            if latest_tp == temp_tp:
                continue

            temp_tp = latest_tp
            _ = sb_reader.ReadImagePlaneBuf(capture, 0, latest_tp-1, 0, channel_names.index(roi_channel),
                                            image_data[frame_counter])

            # maybe it would be better to get the roi indexes and then get those values. bmi should be where it gets it immediately.
            unit_vals = get_roi(image_data[frame_counter], obtain_strc_mask_from_mask(roi_mask))
            baseline_data[:, frame_counter] = unit_vals

            frame_counter += 1
            print(f'*** Countdown: {frame_limit - frame_counter}')
            print(f'Elapsed time: {sb_reader.GetElapsedTime(capture, latest_tp)} msec')  # This is just to ensure that the elapsed time is being updated
    finally:
        if save and frame_counter > 0:
            np.save(path_data['save_path'] / f'{stream_name}.npy', baseline_data, allow_pickle=True)

    print("Streamed successfully!")
    print(image_data)

    task_set['im']['capture'] = capture
    task_set['im']['shape'] = baseline_data.shape

    return baseline_data, task_set


def baseline_acqnvs_3i_sbaccess(task_set, path_data, roi_mask, sb_access):
    frame_limit = int(np.ceil(task_set['im']['fs'] * task_set['im']['time_sec']))
    roi_channel = task_set['im']['roi_channel']
    roi_channel_name = task_set['im']['roi_channel_name']
    stream_name = f'baseline_online_{roi_channel_name}_stream'

    save = task_set['im']['save']
    frame_counter = 0

    if task_set['im']['xy'] is not None:
        sb_access.SetHardwareComponentLocationMicrons(sb_access.MicroscopeHardwareComponent().XYZStage,
                                                      *task_set['im']['xy'])
        sb_access.SetHardwareComponentLocationMicrons(sb_access.MicroscopeHardwareComponent().ZStage,
                                                      *task_set['im']['z'])  # AuxZStage
        sb_access.SetMagnification(task_set['im']['magnification'])
        # print(sb_access.GetSystemFluorDefs())

    # Make sure all is set!!!
    print('STARTING RECORDING!!!')
    sb_access.FocusWindowStreamSetNumberFrames(task_set['im']['frames_to_average'])  # dont think it works
    capture = sb_access.StartStreaming()

    try:
        # Assures that the streaming has started and that the first frame has been captured
        while True:
            res = sb_access.IsStreaming()
            last_capture = sb_access.GetLastImageStreamed(capture)
            if (res and last_capture >= 0):
                break

        # Assures that the red channel is present in the capture
        sb_channel_count = sb_access.GetNumChannels(capture)
        channel_names = [
            sb_access.GetChannelName(capture, channel_index)
            for channel_index in range(sb_channel_count)
        ]
        if roi_channel not in channel_names:
            raise RuntimeError(
                f"'{roi_channel}' not found in SlideBook capture; "
                f"Available channels: {channel_names}"
            )

        # Creates a list of numpy arrays to store the image data for each channel
        rows = sb_access.GetNumYRows(capture)
        cols = sb_access.GetNumXColumns(capture)
        image_data = np.empty((frame_limit, rows, cols), np.uint16)
        baseline_data = np.empty((int(np.max(roi_mask)), frame_limit, rows, cols), np.uint16) # review this line, it may be wrong

        temp_tp = 0
        # Assures that the number of frames captured matches the expected number of frames
        while temp_tp < frame_limit:
            # skips like 2 or 3 frames
            latest_tp = sb_access.GetLastImageStreamed(capture)  # sb_access.GetNumTimepoints(capture)

            # Captures have to be sequential
            if latest_tp == temp_tp:
                continue

            temp_tp = latest_tp

            _ = sb_access.ReadImagePlaneBuf(capture, 0, latest_tp, 0, channel_names.index(roi_channel),
                                            image_data[frame_counter])

            unit_vals = get_roi(image_data[frame_counter], obtain_strc_mask_from_mask(roi_mask))
            baseline_data[:, frame_counter] = unit_vals

            frame_counter += 1
            # print(f'*** Countdown: {frame_limit - frame_counter}')
            # print(f'Elapsed time: {sb_access.GetElapsedTime(capture, latest_tp)} msec')  # This is just to ensure that the elapsed time is being updated
    finally:
        if sb_access.IsStreaming():
            sb_access.StopStreaming()
        if sb_access.GetIsSlideModified(capture):
            # If the slide has been modified, save the image data
            sb_access.SetImageName(capture, stream_name) # *.imgr
            # stream_dir = path_data['sldy_path'] / f'{path_data["sldy_name"]}.dir'
            # stream_matches = list(stream_dir.glob(f'{stream_name}*.imgdir'))
            # if not stream_matches:
            #     raise FileNotFoundError(
            #         f"No stream directory matching '{stream_name}*.imgdir' in {stream_dir}"
            #     )
            # stream_path = (
            #         max(stream_matches, key=lambda path: path.stat().st_mtime)
            #         / 'ImageData_Ch0_TP0000000.npy'
            # )
            # image_data = np.load(stream_path)
            sb_access.SaveSlide(task_set['slide_id'])
            if save:
                np.save(path_data['save_path'] / f'{stream_name}.npy', baseline_data, allow_pickle=True)

    print("Streamed successfully!")
    print(baseline_data)
    width, height, um_per_pixel, camera_name, result = sb_access.GetCameraProperties(-1)

    print("Properties of acquisition:")
    print("Camera Name: ", camera_name)
    print(f"Camera Resolution: ({width},{height})")
    print("Microns per pixel: ", um_per_pixel)

    # Crashes slidebook
    '''
    print("Lens Name: ", sb_access.GetLensName(capture))
    print("Magnification: ", sb_access.GetMagnification(capture))

    n = sb_access.GetNumTimepoints(capture)
    fps = (n-1) / ((sb_access.GetElapsedTime(capture, n - 1) - sb_access.GetElapsedTime(capture, 0))/1000.0)
    print("Frame rate: ", fps)
    '''
    task_set['im']['capture'] = capture
    task_set['im']['shape'] = baseline_data.shape

    print('Finished baseline acquisition')
    play_tone(7000, 1)
    return baseline_data, task_set