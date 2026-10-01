module mul3(input a0, input a1, input a2, input b0, input b1, input b2, output p0, output p1, output p2, output p3, output p4, output p5);
  assign {p5, p4, p3, p2, p1, p0} = {a2, a1, a0} * {b2, b1, b0};
endmodule
