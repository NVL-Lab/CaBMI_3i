import numpy as np
import matplotlib.pyplot as plt

from plots.plot_neurons_baseline import plot_neurons_baseline
from plots.plot_neurons_ensemble import plot_neurons_ensemble

def get_neuron_ensemble(neuron_max, count):
    while True:
        try:
            rois = list(map(int, input(
                f"Enter {count} integers [0–{neuron_max}] separated by spaces: "
            ).split()))

            if len(rois) != count:
                print(f"Please enter exactly {count} integers.")
                continue

            if any(v < 0 or v > neuron_max for v in rois):
                print("All neurons must be within the allowed range.")
                continue

            if len(set(rois)) != len(rois):
                print("Neurons must not repeat within the same ensemble.")
                continue

            return sorted(rois)

        except ValueError:
            print("Please enter valid integers.")

def select_roi_data(roi_data, sel_idxs):
    sel_idxs = np.unique(sel_idxs)
    roi_data_sel = {}

    roi_data_sel['sel_idxs'] = sel_idxs.tolist()
    roi_data_sel['im_bg'] = roi_data['im_bg']
    roi_data_sel['num_rows'] = roi_data['num_rows']
    roi_data_sel['num_cols'] = roi_data['num_cols']
    roi_data_sel['num_rois'] = len(sel_idxs)
    roi_data_sel['roi_bin_cell'] = [roi_data['roi_bin_cell'][i] for i in sel_idxs]
    roi_data_sel['chan_logical'] = roi_data['chan_logical'][:, sel_idxs]
    roi_data_sel['x'] = roi_data['x'][sel_idxs]
    roi_data_sel['y'] = roi_data['y'][sel_idxs]
    roi_data_sel['r'] = roi_data['r'][sel_idxs]

    roi_data_sel['im_roi'] = roi_data['im_bg'].copy()
    roi_data_sel['im_roi_rg'] = roi_data['im_bg'].copy()
    roi_data_sel['roi_mask'] = np.zeros((roi_data_sel['num_rows'], roi_data_sel['num_cols']))
    roi_data_sel['roi_mask_bin'] = np.zeros((roi_data_sel['num_rows'], roi_data_sel['num_cols']))

    for i in range(roi_data_sel['num_rois']):
        roi_num = sel_idxs[i]
        roi_i = roi_data_sel['roi_bin_cell'][i]
        roi_row_idxs, roi_col_idxs = np.where(roi_i)
        roi_data_sel['roi_mask'][roi_row_idxs, roi_col_idxs] = roi_num
        roi_data_sel['roi_mask_bin'][roi_row_idxs, roi_col_idxs] = 1

        chan_idx = np.where(roi_data_sel['chan_logical'][:, i])[0]
        for c in chan_idx:
            chan_im = roi_data_sel['im_roi_rg'][:, :, c]
            chan_im[roi_row_idxs, roi_col_idxs] = 1
            roi_data_sel['im_roi_rg'][:, :, c] = chan_im

    roi_data_sel['im_roi'][:, :, 2] = roi_data_sel['roi_mask_bin']

    # Visualize
    plt.figure(figsize=(8, 8))
    plt.title('Background Image + Rois')
    plt.imshow(roi_data_sel['im_roi'])

    plt.figure(figsize=(8, 8))
    plt.title(f'Total ROIs: {roi_data_sel["num_rois"]}')
    plt.imshow(roi_data_sel['roi_mask'])

    plt.show()

    return roi_data_sel, sel_idxs

def get_neuron_ensembles(base_activity, roi_data, neuron_ensembles, task_set):
    ensemble_count = task_set['cb']['ensemble_count']
    neurons_per_ensemble = task_set['cb']['neurons_per_ensemble']

    plot_neurons_baseline(base_activity, None, None, roi_data['num_rois'])

    ensemble_count_diff = ensemble_count - len(neuron_ensembles)
    for _ in range(100):
        if ensemble_count_diff == 0:
            print("No more ensembles to select.")
            break
        elif ensemble_count_diff < 0:
            raise RuntimeError(
                "More ensembles selected than required. "
                "Please start again."
            )

        ensembles = []
        overlap = False

        for count in range(ensemble_count_diff):
            print(f"Selecting neuron ensemble {count + 1}")
            ensemble = get_neuron_ensemble(
                roi_data['num_rois'],
                neurons_per_ensemble,
            )

            if any(set(ensemble) & set(existing) for existing in ensembles):
                print("This ensemble shares neurons with a previous one. Please start again.")
                overlap = True
                break

            ensembles.append(ensemble)

        if not overlap:
            neuron_ensembles = ensembles
            break

    if len(neuron_ensembles) != ensemble_count:
        raise RuntimeError(
            "Could not select non-overlapping neuron ensembles "
            "within 100 attempts."
        )

    plot_neurons_ensemble(
        base_activity,
        neuron_ensembles[0] + neuron_ensembles[1],
        [1] * len(neuron_ensembles[0]) + [2] * len(neuron_ensembles[1]),
    )
    select_roi_data(
        roi_data,
        list(set(neuron_ensembles[0]) | set(neuron_ensembles[1]))
    )

    baseline_frame_rate = np.sum(~np.isnan(base_activity[0, :])) / task_set['cb']['baseline_len']
    sec_per_reward_range = np.array(task_set['cb']['sec_per_reward_range'])
    frames_per_reward_range = sec_per_reward_range * baseline_frame_rate
    print('Time (s) per reward range:')
    print(sec_per_reward_range)
    print('Frames per reward range:')
    print(frames_per_reward_range)
    print('Reward per frame range:')
    print(1. / frames_per_reward_range)

    return neuron_ensembles, frames_per_reward_range