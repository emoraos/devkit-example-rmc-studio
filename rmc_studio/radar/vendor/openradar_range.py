# File version: 0.5.3
# Copyright 2019 The OpenRadar Authors. All Rights Reserved.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#     http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
# ==============================================================================

# The range resolution and FFT routines from OpenRadar at
# 65bcd6287af31685acf8b0c32f4505e0f6faab94. The caller applies the FFT window.
import numpy as np


def range_resolution(num_adc_samples, adc_rate_ksps, slope_mhz_per_us):
    adc_sample_period_usec = 1000.0 / adc_rate_ksps * num_adc_samples
    bandwidth_hz = slope_mhz_per_us * adc_sample_period_usec * 1e6
    return 299792458 / (2.0 * bandwidth_hz)


def range_processing(adc_data):
    return np.fft.fft(adc_data, axis=-1)
