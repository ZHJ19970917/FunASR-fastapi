export interface MicStreamOptions {
  sampleRate: number
  frameMs: number
}

export class MicrophoneStreamer {
  private context?: AudioContext
  private mediaStream?: MediaStream
  private source?: MediaStreamAudioSourceNode
  private processor?: ScriptProcessorNode
  private silentGain?: GainNode

  constructor(private readonly options: MicStreamOptions) {}

  async start(onChunk: (pcm: ArrayBufferLike) => void): Promise<void> {
    this.mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    })
    this.context = new AudioContext()
    this.source = this.context.createMediaStreamSource(this.mediaStream)
    this.processor = this.context.createScriptProcessor(4096, 1, 1)
    this.silentGain = this.context.createGain()
    this.silentGain.gain.value = 0

    const samplesPerFrame = Math.round(this.context.sampleRate * this.options.frameMs / 1000)
    let chunks: Float32Array[] = []
    let buffered = 0
    this.processor.onaudioprocess = (event) => {
      const input = new Float32Array(event.inputBuffer.getChannelData(0))
      chunks.push(input)
      buffered += input.length
      while (buffered >= samplesPerFrame) {
        const frame = new Float32Array(samplesPerFrame)
        let offset = 0
        while (offset < samplesPerFrame && chunks.length) {
          const current = chunks[0]
          const available = samplesPerFrame - offset
          if (current.length <= available) {
            frame.set(current, offset)
            offset += current.length
            chunks.shift()
          } else {
            frame.set(current.subarray(0, available), offset)
            chunks[0] = current.subarray(available)
            offset = samplesPerFrame
          }
        }
        buffered -= samplesPerFrame
        onChunk(this.toPcm16(this.resample(frame, this.context!.sampleRate, this.options.sampleRate)).buffer)
      }
    }
    this.source.connect(this.processor)
    this.processor.connect(this.silentGain)
    this.silentGain.connect(this.context.destination)
  }

  async stop(): Promise<void> {
    this.processor?.disconnect()
    this.source?.disconnect()
    this.silentGain?.disconnect()
    this.mediaStream?.getTracks().forEach((track) => track.stop())
    await this.context?.close().catch(() => undefined)
    this.context = undefined
    this.mediaStream = undefined
    this.source = undefined
    this.processor = undefined
    this.silentGain = undefined
  }

  private resample(input: Float32Array, sourceRate: number, targetRate: number): Float32Array {
    if (sourceRate === targetRate) return input
    const ratio = sourceRate / targetRate
    const output = new Float32Array(Math.round(input.length / ratio))
    for (let index = 0; index < output.length; index += 1) {
      const position = index * ratio
      const before = Math.floor(position)
      const after = Math.min(before + 1, input.length - 1)
      const fraction = position - before
      output[index] = input[before] * (1 - fraction) + input[after] * fraction
    }
    return output
  }

  private toPcm16(input: Float32Array): Int16Array {
    const output = new Int16Array(input.length)
    for (let index = 0; index < input.length; index += 1) {
      const sample = Math.max(-1, Math.min(1, input[index]))
      output[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff
    }
    return output
  }
}
